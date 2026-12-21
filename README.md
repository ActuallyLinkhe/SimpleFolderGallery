# Simple Folder Gallery

A simple recursive folder media viewer for Windows, written in Python using PySide6.

Designed for browsing image collections, comics and manga organized into folders without having to open each folder separately.

Browse images, PDF pages, animations and videos across a parent folder and all its subfolders as one continuous file list.

[Download](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases/latest) · [Report an issue](https://github.com/ActuallyLinkhe/SimpleFolderGallery/issues) · [License](LICENSE)

## Download

Visit the [Releases page](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases), download `Simple Folder Gallery.exe` from an available release and run it directly.

Official releases use the version format `vX.Y.Zr`. Development builds use `vX.Y.Z-NNb` and are published as pre-release everyday.

## Getting started

Open a parent folder using **File > Open parent folder** (`Ctrl+O`). The gallery scans the folder recursively and presents its supported media as a continuous sequence.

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

Files directly inside the parent folder are also included. Numbered folders and pages are sorted numerically. You can also drag a supported file onto the viewer or open it through Windows' Open with menu to browse its containing folder.

## Supported media

| Media | Formats |
| --- | --- |
| Static images | PNG, JPEG, BMP, TIFF, WebP, GIF, ICO and other formats supported by Qt image readers |
| Animated images | GIF, WebP, APNG (including animated PNG files) |
| Photoshop | PSD (flattened composite, including transparency) |
| Documents | PDF, including multipage and password-protected documents |
| Videos | MP4, M4V, MKV, WebM, MOV, AVI, WMV, MPEG, MPG |

Image format availability depends on the installed or bundled Qt image plugins. Video playback depends on the codecs supported by Qt Multimedia; not every file using a listed extension is guaranteed to play.

PDFs are treated as virtual folders, with each page displayed separately. Pages are rendered at up to 300 DPI, with a maximum dimension of 8192 pixels. Password-protected PDFs stored the password locally using Windows DPAPI encryption and can be removed under **Options > Clear saved PDF passwords**.

Animations and videos occupy one gallery page each. They play automatically and loop by default. Disabling looping stops playback at the end without advancing to the next gallery page.

## Features

- Search folders by name and files by filename, either across the entire collection or within a selected folder.
- Jump directly to a page within the current folder or the entire collection.
- Reopen the last folder, access up to ten recent folders or automatically reload the last folder on startup.
- Copy the displayed image, PDF page or playback frame to the clipboard, save an unchanged copy of the original file or locate it in Windows Explorer.
- View detected loading errors under **View > Unreadable files**. Ordinary media is validated on demand to keep large folder scans fast.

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

### Playback controls

Animations and videos have a playback bar with play/pause, restart, timeline and loop controls. Videos also have volume and mute controls.

| Input | Action |
| --- | --- |
| K | Play / pause |
| J / L | Previous / next frame while paused |
| M | Toggle video mute |
| Down / Up | Decrease / Increase video volume by 5% |
| Left / Right | Decrease / Increase video volume by 1% |

The playback shortcuts K, J, L and M can be changed under **Options > Keybinds**. Video frame stepping is approximate. Playback continues in fullscreen and fixed-image mode.

### Fixed-image mode

Press `F11` to display only the current image in a movable, resizable window that preserves its aspect ratio. Normal page navigation and zoom controls are disabled in this mode. Drag the image to move the window, double click to maximize it, or press `Esc`, `F11` or right click to exit.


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

Release changelogs are automatically generated from commit messages. When possible, append one of the following suffixes to the commit title or to individual lines in the commit description to help categorize changes:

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

A commit description can contain multiple changes, each on its own line:

```text
Improved media handling [refactor]

Added a new feature [feat]
Fixed a playback issue [fix]
Reduced loading time [perf]
```

The title and each description line ending in a recognized suffix are listed separately in the changelog, linked to the same commit. Untagged description lines are ignored. Suffixes are case-insensitive and optional; titles without a recognized suffix are listed under **Other changes**. `[skip]` excludes only the line it is appended to.

A `[feat]` suffix in either the title or a description line triggers a minor version increment for official releases unless a major increment is requested.

## License

Simple Folder Gallery is licensed under the [Mozilla Public License 2.0](LICENSE).

The application uses icons from [Lucide](https://lucide.dev/). See the [third-party icon license](assets/icons/LICENSE) for licensing information.