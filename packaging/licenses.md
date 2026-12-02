# Sources for the bundled notices

The project license is the Free Software Foundation's unmodified [AGPLv3 text](https://www.gnu.org/licenses/agpl-3.0.txt). Planstunde and the owner's adapted build helpers are offered under AGPL-3.0-or-later. Third-party components retain their upstream licenses.

The standalone builders copy the CPython license and the license files supplied by the locked Python runtime dependencies. The following texts supplement those files. When updating a dependency or toolchain, check its notice files against the new artifacts.

| Files under `packaging/licenses/` | Source |
| --- | --- |
| GPL-3.0.txt and LGPL-3.0.txt | The Free Software Foundation’s [GPLv3](https://www.gnu.org/licenses/gpl-3.0.txt) and [LGPLv3](https://www.gnu.org/licenses/lgpl-3.0.txt) texts for the Qt runtime and bindings |
| Qt-attributions.txt | Copyright and license blocks from the [Qt 6.12 attribution catalog](https://doc.qt.io/qt-6.12/licenses-used-in-qt.html), including optional modules. Each entry links to its source and indexes the verbatim blocks. |
| curl-impersonate/ | License files in the [2.3.1 upstream native archive](https://github.com/lexiforest/curl-impersonate/releases/tag/v2.3.1) used by curl-cffi 0.17 and the mobile recipes |
| OpenSSL.txt | [OpenSSL license](https://github.com/openssl/openssl/blob/openssl-3.5.9/LICENSE.txt) |
| ICU-73.txt | [ICU 73 license and notices](https://github.com/unicode-org/icu/blob/release-73-2/icu4c/LICENSE) for the Linux Qt libraries |
| GCC-runtime-exception.txt | [GCC runtime library exception](https://gcc.gnu.org/onlinedocs/libstdc++/manual/license.html) for the bundled Linux runtime |
| libffi.txt | [libffi license](https://github.com/libffi/libffi/blob/v3.4.2/LICENSE) |
| python-for-android.txt | [Kivy copyright and MIT license](https://github.com/kivy/python-for-android/blob/699e62353398b08aaa18eb6695b6cc49c4628f69/LICENSE) for the patched Android bootstrap |
