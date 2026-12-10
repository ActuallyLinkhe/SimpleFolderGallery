# Simple Folder Gallery

A simple recursive folder image viewer for Windows, written in Python using PySide6.

Designed for browsing image collections, comics and manga organized into folders without having to open each folder separately.

Browse multiple images across a parent folder and all its subfolders as just one big file list.

[Download](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases/latest) · [Report an issue](https://github.com/ActuallyLinkhe/SimpleFolderGallery/issues) · [License](LICENSE)

## Download

Visit the [Releases page](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases), download `Simple Folder Gallery.exe` from an available release and run it directly.

## Getting started

Open a parent folder using **Open > Open parent folder** (`Ctrl+O`). The gallery scans the folder recursively and presents its images as a continuous sequence.

For example:

```text
Collection/
├── [01] Chapter One/
│   ├── page_1.png
│   ├── page_2.png
│   └── page_10.png
├── [02] Chapter Two/
│   ├── page_1.jpg
│   └── page_2.jpg
└── [02-1] Extra/
    └── page_1.png
```

Folders beginning with `[number]` or `[number-number]` are sorted numerically. Other folder names are supported as well. Images with numbers at the end of their filenames are sorted by those numbers, so `page_2.png` comes before `page_10.png`.

Images directly inside the parent folder are also included. Supported image formats depend on the Qt image readers available to the application.

## Controls

### Mouse controls

| Input | Action |
| --- | --- |
| Left click / Scroll down | Next page |
| Right click / Scroll up | Previous page |
| Ctrl + Scroll | Zoom in or out |
| Shift + Scroll | Pan vertically |
| Alt + Scroll | Pan horizontally |
| Middle mouse button + Drag | Pan image |

Zoom and panning bindings can be changed under **Options > Keybinds**.

### Fixed-image mode

Press `F11` to display only the current image in a movable, resizable window that preserves its aspect ratio. Normal page navigation and zoom controls are disabled in this mode.


## Running / Building from source

#### Pre-requisites

Python 3.15.2 is recommended, as it is used for official builds. Git is recommended for accurate commit and contributor metadata.

Clone the repository:

```bat
git clone https://github.com/ActuallyLinkhe/SimpleFolderGallery.git
cd SimpleFolderGallery
```

Install the dependencies by running:

```bat
install_dependencies.bat
```

#### Running / Building

To launch the application, run:

```bat
python gallery.py
```

Or, to compile into an executable, run:

```bat
build.bat
```

The script uses PyInstaller and the included `SimpleFolderGallery.spec` configuration to produce a Windows executable in the `dist` directory.

## Contributing

Bug reports, suggestions and pull requests are welcome. When reporting a problem, include the version and commit hash shown in the About window, along with steps to reproduce the issue.

### Commit messages

Release changelogs are automatically generated from commit messages. When possible, append one of the following suffixes to your commit message to help categorize changes:

| Suffix | Category |
| --- | --- |
| `[feat]` | New features |
| `[fix]` | Bug fixes |
| `[perf]` | Performance improvements |
| `[refactor]` | Code improvements |
| `[docs]` | Documentation |
| `[build]` | Build and compilation |
| `[ci]` | GitHub Actions |
| `[skip]` | Excluded from changelog |

For example: `Added new feature [feat]`

Suffixes are case-insensitive and optional. Commits without a recognized suffix are listed under **Other changes** in the release changelog.

## License

Simple Folder Gallery is licensed under the [Mozilla Public License 2.0](LICENSE).

Created by [ActuallyLinkhe](https://github.com/ActuallyLinkhe).