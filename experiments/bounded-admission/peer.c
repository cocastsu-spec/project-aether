#define _POSIX_C_SOURCE 200809L
#include <time.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <sys/mman.h>
#include <sys/poll.h>
#include <unistd.h>
#include <string.h>
#include <assert.h>
#include <openssl/sha.h>
typedef unsigned long long N;
#define SZ (1024*640*4)
static char golden[129][6][65];
static int id,tx,rx,g,req,nxt;
static FILE *logfptr;
static unsigned char *map;
static N now(void){struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));return (N)t.tv_sec*1000000000ULL+t.tv_nsec;}
static void sleep_abs(N t){struct timespec a={t/1000000000ULL,t%1000000000ULL};assert(!clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&a,0));}
typedef struct {int i,epoch,seq,rid,writes; N t,sent,admit,callback,render,rx,read,ok; char status[24];} Row;
static Row call(int dest,int epoch,int ack,int rid,const char *op,const char *verdict){
 char b[256];Row r={0}; r.t=now();
 int n=snprintf(b,sizeof b,"%d %d %d %d %s lane-%d-%03d\n",dest,epoch,ack,rid,op,id,g);
 assert(write(tx,b,n)==n);r.sent=now();
 if(!strcmp(verdict,"DROPPED")){
  struct pollfd f={rx,POLLIN,0};assert(poll(&f,1,25)==0);
  strcpy(r.status,verdict); r.rx=now(); return r;
 }
 ssize_t len=read(rx,b,sizeof b-1);r.rx=now();assert(len>0 && b[len-1]=='\n');b[len]=0;
 assert(sscanf(b,"%23s%d%d%d%d%llu%llu%llu%d",r.status,&r.i,&r.epoch,&r.seq,&r.rid,&r.admit,&r.callback,&r.render,&r.writes)==9);
 if(strcmp(r.status,verdict))fprintf(stderr,"op=%s expected=%s got=%s\n",op,verdict,b);
 assert(!strcmp(r.status,verdict)&&r.i==id&&r.rid==rid);
 return r;
}
static void save_frame(const char *note){
 char p[64];snprintf(p,sizeof p,"%s-%d-%d.bgra",note,id,g);
 FILE *f=fopen(p,"wbx");assert(f);assert(fwrite(map,1,SZ,f)==SZ);assert(!fclose(f));
}
static void digest(char *out){
 unsigned char h[32];SHA256_CTX c;
 assert(SHA256_Init(&c)&&SHA256_Update(&c,map+104*4096,64*4096)&&SHA256_Update(&c,map+204*4096,70*4096)&&SHA256_Update(&c,map+490*4096,64*4096)&&SHA256_Final(h,&c));
 for(int k=0;k<32;k++)snprintf(out+2*k,3,"%02x",h[k]);
}
static char document[129][64];
static void filecheck(void){
 char p[64],expect[64],got[64];
 snprintf(p,sizeof p,"doc-%d-%d.txt",id,g);int n=snprintf(expect,64,"lane-%d-%03d\n",id,g);
 FILE *f=fopen(p,"rb");assert(f);assert(fread(got,1,64,f)==(size_t)n);assert(!memcmp(got,expect,n));assert(!ferror(f)&&feof(f));assert(!fclose(f));
 if(!document[g][0])memcpy(document[g],got,n);
}
static void emit(const char *op,Row r,const char *frame){
 fprintf(logfptr,"%d %d %s %s %d %d %llu %llu %llu %llu %llu %llu %llu %llu %s\n",g,id,op,r.status,r.seq,r.writes,r.t,r.sent,r.admit,r.callback,r.render,r.rx,r.read,r.ok,frame);
}
static void control(int target,int generation,int ack,int q,const char *op,const char *verdict){
 Row r=call(target,generation,ack,q,op,verdict); assert(!r.callback&&!r.render);emit(op,r,"-");
}
static void stage(const char *op,int stall){
 Row r=call(id,g,nxt,++req,op,"OK"); assert(r.epoch==g&&r.seq==nxt+1);
 if(stall){
  N start=now(); printf("held %llu\n",start);
  // No ACK; a second operation cannot overwrite the outstanding frame.
  control(id,g,0,++req,"save","BUSY");sleep_abs(start+50000000ULL);
 }
 char h[65]; r.read=now();digest(h);
 if(strcmp(h,golden[g][r.seq]))fprintf(stderr,"image differs %d/%d/%d\n",id,g,r.seq);
 assert(!strcmp(h,golden[g][r.seq]));nxt=r.seq;
 if(!strcmp(op,"save")){filecheck();assert(r.writes==g);}
 r.ok=now();emit(op,r,h);
 if(g==1&&(nxt==5||stall))save_frame(op);
}
int main(int argc,char **argv){
 assert(argc==6);id=atoi(argv[1]);tx=atoi(argv[2]);rx=atoi(argv[3]);int fd=atoi(argv[4]),rounds=atoi(argv[5]);
 map=mmap(NULL,SZ,PROT_READ,MAP_SHARED,fd,0);assert(map!=MAP_FAILED);close(fd);
 setbuf(stdout,NULL);FILE *oracle=fopen("oracle.txt","r");assert(oracle);
 int i,a,s;char h[65];
 while(fscanf(oracle,"%d%d%d%64s",&i,&a,&s,h)==4){assert(a>0&&a<=128&&s>0&&s<=5);if(i==id)strcpy(golden[a][s],h);}
 fclose(oracle);char name[32];snprintf(name,32,"peer-%d.trace",id);logfptr=fopen(name,"wx");assert(logfptr);
 printf("ready %d\n",getpid());
 for(g=1;g<=rounds;g++){
  int stall=0;N start;assert(scanf("%d %llu",&stall,&start)==2);
  if(start)sleep_abs(start);
  nxt=0;stage("open",0);
  if(g==2){
   control(id,1,5,++req,"save","STALE");
   control(3-id,g,nxt,++req,"save","WRONG");
   control(id,g,0,++req,"entry","BUSY");
  }
  stage("entry",0);stage("type",stall);
  if(g==rounds){
   int q=++req;Row drop=call(id,g,nxt,q,"loss","DROPPED");emit("loss",drop,"-");
   filecheck();Row u=call(id,g,nxt,q,"lookup","UNKNOWN");assert(u.writes==g&&u.seq==4);emit("lookup",u,"-");
   // Controlled duplicate ID negative: must not dispatch a second Save.
   control(id,g,nxt,q,"save","DUPLICATE");assert(!u.callback);
   digest(h);assert(!strcmp(h,golden[g][4]));nxt=4;
  }else stage("save",0);
  stage("entry",0);filecheck();
  printf("done %d\n",g);int closeok=0;assert(scanf("%d",&closeok)==1&&closeok==1);
  Row end=call(id,g,nxt,++req,"close","OK");assert(end.writes==g&&end.seq==0);emit("close",end,"-");
  printf("closed %d\n",g);
 }
 snprintf(name,32,"peer-%d.saved",id);FILE *saved=fopen(name,"wx");assert(saved);
 for(int j=1;j<=rounds;j++)assert(fputs(document[j],saved)>=0);
 assert(!fclose(saved));
 assert(!fclose(logfptr)&&!munmap(map,SZ));close(rx);close(tx);return 0;
}

