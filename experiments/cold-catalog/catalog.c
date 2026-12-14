// Single-writer immutable cold Aether catalog experiment. NOT live workers.
// Only run in an empty private test directory. Linux C11; no external libraries.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
enum { N=1000000, R=32, H=4096, B=2048, Q=10000 };
static uint8_t batch[B*R];
static uint32_t crc[256];
static uint64_t ns[Q];
static const char *name="cold.bin";
static void die(const char*s){perror(s);exit(2);}
static void check(int x,const char*s){if(!x){fprintf(stderr,"REJECT: %s\n",s);exit(3);}}
static uint64_t now(void){struct timespec t;if(clock_gettime(CLOCK_MONOTONIC,&t))die("clock");return (uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void put(uint8_t*p,uint32_t x){for(int j=0;j<4;j++)p[j]=(uint8_t)(x>>(8*j));}
static void init(void){for(uint32_t i=0;i<256;i++){uint32_t x=i;for(int b=0;b<8;b++)x=(x>>1)^((x&1)?0xedb88320u:0);crc[i]=x;}}
static uint32_t sum(const uint8_t*p,int n){uint32_t x=~0u;while(n--)x=crc[(x^*p++)&255]^(x>>8);return ~x;}
static void record(uint8_t*p,unsigned i){
  put(p,i);put(p+4,1+i%997);put(p+8,i+17);put(p+12,1+i%13);
  put(p+16,1+i%23);put(p+20,2+i%41); // generation, lease epoch
  p[24]=1;p[25]=1;p[26]=0;p[27]=0; // desired=observed=dormant, reserved
  put(p+28,sum(p,28)); // CRC32, not a credential
}
static void header(uint8_t*p){memset(p,0,H);memcpy(p,"AETHCOLD",8);put(p+8,1);put(p+12,R);put(p+16,N);put(p+20,sum(p,20));}
static void write_all(int fd,const uint8_t*p,size_t n){while(n){ssize_t w=write(fd,p,n);if(w<0&&errno==EINTR)continue;if(w<=0)die("write");p+=w;n-=(size_t)w;}}
static void read_at(int fd,uint8_t*p,size_t n,off_t o){while(n){ssize_t r=pread(fd,p,n,o);if(r<0&&errno==EINTR)continue;if(r<0)die("pread");check(r>0,"unexpected EOF");p+=r;n-=(size_t)r;o+=r;}}
static long field(const char*file,const char*prefix){
 FILE*f=fopen(file,"r");if(!f)return -1;char s[256];long out=-1;
 while(fgets(s,sizeof s,f)){if(!strncmp(s,prefix,strlen(prefix))){out=atol(s+strlen(prefix));break;}}
 fclose(f);return out;
}
static void stats(const char *op){
 long rss=field("/proc/self/smaps_rollup","Rss:"),pss=field("/proc/self/smaps_rollup","Pss:"),hwm=field("/proc/self/status","VmHWM:");
 struct rusage u;if(getrusage(RUSAGE_SELF,&u))die("getrusage");
 printf("{\"phase\":\"%s\",\"rss_kib\":%ld,\"pss_kib\":%ld,\"vmhwm_kib\":%ld,\"ru_maxrss_kib\":%ld,\"user_us\":%ld,\"sys_us\":%ld}\n",op,rss,pss,hwm,u.ru_maxrss,(long)u.ru_utime.tv_sec*1000000+u.ru_utime.tv_usec,(long)u.ru_stime.tv_sec*1000000+u.ru_stime.tv_usec);
}
static void create(void){
 uint64_t t=now(); int dir=open(".",O_DIRECTORY|O_RDONLY);if(dir<0)die("directory");
 int fd=open(".staging",O_CREAT|O_EXCL|O_WRONLY|O_NOFOLLOW,0600);if(fd<0)die("create");
 header(batch);write_all(fd,batch,H);
 for(int i=0;i<N;i+=B){int n=N-i<B?N-i:B;for(int k=0;k<n;k++)record(batch+k*R,(unsigned)(i+k));write_all(fd,batch,n*R);}
 uint64_t a=now();if(fsync(fd)||close(fd))die("file sync");
 if(renameat2(dir,".staging",dir,name,RENAME_NOREPLACE))die("publish");
 if(fsync(dir)||close(dir))die("directory sync");
 uint64_t b=now();printf("{\"create\":%d,\"row_bytes\":%d,\"batch_rows\":%d,\"encode_write_ns\":%"PRIu64",\"sync_publish_ns\":%"PRIu64",\"total_ns\":%"PRIu64"}\n",N,R,B,a-t,b-a,b-t);
}
static int cmp(const void*a,const void*b){uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;return (x>y)-(x<y);}
static void verify(void){
 uint64_t t=now();int fd=open(name,O_RDONLY|O_NOFOLLOW);if(fd<0)die("open");
 struct stat st;if(fstat(fd,&st))die("stat");check(st.st_size==H+N*R,"file size");
 uint8_t ref[H];header(ref);read_at(fd,batch,H,0);check(!memcmp(ref,batch,H),"bad header");
 uint64_t a=now();
 for(int i=0;i<N;i+=B){int n=N-i<B?N-i:B;read_at(fd,batch,n*R,H+i*R);for(int k=0;k<n;k++){record(ref,(unsigned)(i+k));check(!memcmp(batch+k*R,ref,R),"bad row, fields or CRC");}}
 uint64_t b=now(); unsigned j=888;
 for(int k=0;k<Q;k++){
   j=(j+736879)%N; // co-prime to 10^6: unique deterministic scattered slots
   uint64_t start=now();read_at(fd,batch,R,H+j*R);record(ref,j);check(!memcmp(batch,ref,R),"lookup mismatch");ns[k]=now()-start;
 }
 uint64_t c=now();if(close(fd))die("close");qsort(ns,Q,sizeof ns[0],cmp);
 printf("{\"verify\":%d,\"file_bytes\":%jd,\"allocated_bytes\":%jd,\"open_header_ns\":%"PRIu64",\"full_scan_ns\":%"PRIu64",\"scattered_verified\":%d,\"scattered_ns\":%"PRIu64",\"p50_ns\":%"PRIu64",\"p95_ns\":%"PRIu64",\"p99_ns\":%"PRIu64",\"max_ns\":%"PRIu64"}\n",N,(intmax_t)st.st_size,(intmax_t)st.st_blocks*512,a-t,b-a,Q,c-b,ns[Q/2-1],ns[95*Q/100-1],ns[99*Q/100-1],ns[Q-1]);
}
int main(int argc,char**argv){
 check(argc==2,"usage: catalog create|verify");init();stats("boot");
 if(!strcmp(argv[1],"create"))create();else if(!strcmp(argv[1],"verify"))verify();else check(0,"argument");
 stats(argv[1]);return 0;
}

