# Third-party notices

Accessible Manga Reader is free software under the GNU General Public
License version 3 or later. The full text is in [LICENSE](LICENSE), and
the complete source for every release is in this repository.

The components below are distributed under their own licences, all of which
are compatible with GPL v3.

## Included in the downloads

| Component | Purpose | Licence |
| --- | --- | --- |
| [wxPython](https://wxpython.org/) | User interface | LGPL v2 or later, with the wxWindows exception |
| [Requests](https://requests.readthedocs.io/) | API requests | Apache 2.0 |
| [Pillow](https://python-pillow.org/) | Image processing | MIT-CMU |
| [pypdfium2](https://github.com/pypdfium2-team/pypdfium2) | PDF import and export validation | Apache 2.0 / BSD-3-Clause |
| [lameenc](https://github.com/chrisstaite/lameenc) | Writing MP3 files | LGPL v3 or later |
| [rustfluent](https://github.com/kraken-tech/python-rustfluent) | The app's sentences | BSD-3-Clause |
| [pywin32-ctypes](https://github.com/enthought/pywin32-ctypes) | API keys in the Windows Credential Manager | BSD-3-Clause |
| [NumPy](https://numpy.org/) | Offline speech generation | BSD-3-Clause |
| [kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx) | Offline speech generation | MIT |
| [ONNX Runtime](https://onnxruntime.ai/) | Offline model runtime | MIT |
| [Misaki](https://github.com/hexgrad/misaki) | Offline speech phonemization | Apache 2.0 |
| [eSpeak NG](https://github.com/espeak-ng/espeak-ng) | Offline speech phonemization | GPL v3 or later |
| [phonemizer-fork](https://github.com/thewh1teagle/phonemizer-fork) | Offline speech phonemization | GPL v3 or later |

These bring smaller parts along, which are on [PyPI](https://pypi.org/) under the same names:

- MIT: addict, attrs, charset-normalizer, cn2an, dlinfo, jieba, jsonschema, jsonschema-specifications, language-tags,
  ordered-set, proces, pyparsing, pypinyin, pypinyin-dict, referencing, rpds-py, termcolor, urllib3
- BSD: babel, cloudpickle, idna, isodate, joblib, protobuf, python-dateutil, rdflib, uritemplate
- Apache 2.0: csvw, flatbuffers, packaging, regex, rfc3986, segments, tzdata
- MPL 2.0: certifi
- PSF: Python itself, and typing_extensions

The programs are put together by [PyInstaller](https://pyinstaller.org/), whose licence allows that for any program.

## Downloaded for offline speech

The offline voice model is downloaded from a kokoro-onnx release on first use
and verified against a known checksum.

| Component | Licence |
| --- | --- |
| [Kokoro-82M](https://huggingface.co/hexgrad/Kokoro-82M) model weights and voices | Apache 2.0 |

Kokoro is built on [StyleTTS 2](https://github.com/yl4579/StyleTTS2) and
was trained partly on permissively licensed audio, including CC BY
material. Its model card lists those sources in full.

## Exported content

The licences above do not apply to exported text or audio. Copyright in the
source comic remains separate from the application and speech components.
