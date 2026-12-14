# Dependency and distribution notes

This is a source-only research repository. It does not ship upstream dependencies or compiled Aether binaries. Installing those dependencies does not put them under the license selected for Aether source.

- The Linux Qt GUI, Visual20 worker, and several Aether test fixtures import or require **PyQt5**. Install it separately through the platform's package manager (for example, Debian's `python3-pyqt5`), as described in [Visual20's README](visual20/README.md). Riverbank offers [PyQt under GPLv3 or a commercial license](https://www.riverbankcomputing.com/software/), not LGPL. **Qt and its plugins are separate**; their applicable terms depend on the actual build and modules.
- Depending on the experiment, the Python and system tools can also require Pillow, psutil, FFmpeg, Bubblewrap, or util-linux. See each experiment's documentation; no blanket license statement covers those dependencies.
- Before publishing an executable, wheel, installer, container, or other build that incorporates or ships dependencies, review that exact build's license compatibility and any notice, corresponding-source, and redistribution obligations. See [Riverbank's FAQ](https://www.riverbankcomputing.com/commercial/license-faq). The source-only repository is not evidence that any future package satisfies those obligations.
