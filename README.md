# Project Aether

Research prototypes for lightweight Linux GUI sessions and cooperative **ViewBoxes**. A ViewBox is a separately addressable view of a cooperating app, not a separate native desktop, security boundary, or promise of independent Windows focus and input.

## Repository layout

- [visual20/](visual20/): Python/Qt runtime snapshot, broker and MCP adapter, plus the baseline, candidate, and visual verification harness.
- [experiments/](experiments/): single-app multi-view implementations, pixel verification, two-client admission, memory, and scale experiments. The cold catalog is C and allocates records, not running desktops.
- [qa/](qa/): source for independent local test harnesses; their historical results do not certify a product release.
- `archive/` (where present): preserved source snapshots of earlier releases, not dependencies to install alongside the current snapshot.

## Verify the source

From this directory, use Python 3.11+:

```sh
python3 verify_source.py
cd visual20
python3 -I -B visual20.py --help
```

This is a source-only publication. Raw runs, screenshots, videos, virtual environments, secrets, and private lab notes are not part of the repository. Historical instructions that verify whole archived runs need their original evidence bundles. Some historical harnesses also refer to lab-local paths and are preserved as experiments, not supported entry points. See [the Visual20 notes](visual20/README.md) for Linux/Qt dependencies and scope.

The **10 MB per active ViewBox** and **10 ms maximum** targets are not certified. Sampled process memory is not a hard cap. Several paired and burst GUI trials missed 10 ms. No Windows runtime, general native desktop isolation, or end-to-end AI perception latency has been validated by these experiments.

## License

Aether-authored source is under [MIT](LICENSE). See [dependency and distribution notes](DEPENDENCIES.md) for PyQt5 and other upstream components.
