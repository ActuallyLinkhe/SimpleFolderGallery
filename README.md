# Simple Folder Gallery

A simple recursive folder media viewer for Windows, written in Python using PySide6.

Designed for browsing image collections, comics and manga organized into folders without having to open each folder separately.

Browse images, PDF pages, animations and videos across a parent folder and all its subfolders as one continuous file list.

[Download](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases/latest) · [Report an issue](https://github.com/ActuallyLinkhe/SimpleFolderGallery/issues) · [License](LICENSE)

## Download

Visit the [Releases page](https://github.com/ActuallyLinkhe/SimpleFolderGallery/releases) and choose either edition:

- `Simple Folder Gallery.exe`: standalone executable, no installation required.
- `Simple Folder Gallery Setup.exe`: per-user installer with a customizable destination and optional shortcuts and Windows Explorer context menu entries. The installed edition, like running directly from `gallery.py`, avoids repeated standalone extraction on startup, increasing startup speed.

By default, the installer creates a Start menu shortcut and enables folder context menu entries. Desktop shortcuts and supported-file context menu entries are optional and disabled by default. Updates remember the installation path and selected tasks, and all editions (script, portable exe and installed) share application settings. Uninstalling preserves application settings.

Versioned builds check for newer official releases on startup and offer to open the release page. Dismissing a release suppresses further notifications for that version. This can be disabled under **Options > Check for updates on startup**. No updates are downloaded or installed automatically.

Official releases use the version format `vX.Y.Zr`. Development builds use `vX.Y.Z-NNb` and are published as pre-releases weekly (Monday at 03:00 UTC), or manually through GitHub Actions.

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

The following controls use their default bindings. Configurable bindings can be changed under **Options > Keybinds**.

### Mouse controls

| Input | Action |
| --- | --- |
| Left click / Scroll down | Next page |
| Right click / Scroll up | Previous page |
| Mouse 5 | Next page |
| Mouse 4 | Previous page |
| Ctrl + Scroll | Zoom in or out |
| Shift + Scroll | Pan vertically |
| Alt + Scroll | Pan horizontally |
| Middle mouse button + Drag | Pan image |

Clicking inside a displayed video toggles playback instead of advancing to the next page. Left- and right-click page navigation can be disabled using **Enable mouse click navigation** under **Options > Keybinds**, without disabling video playback clicks, scrolling or other navigation bindings.

The scroll modifiers and mouse side-button bindings are configurable. Middle mouse button panning is fixed.

### Keyboard controls

| Input | Action |
| --- | --- |
| Left / Right | Previous / next page |
| Down / Up | Decrease / increase video volume by 5% |
| Space | Play / pause animation or video |
| Enter | Toggle fullscreen |
| Ctrl + Plus / Minus | Increase / decrease zoom by 10 percentage points |
| Ctrl + R | Reset zoom |

The arrow keys and Space playback binding can be changed under **Options > Keybinds**. Ctrl + Equals also increases zoom. Press `Esc` to exit fullscreen.

### Playback controls

Animations and videos have a playback bar with play/pause, restart, timeline and loop controls. Videos also have volume and mute controls.

| Input | Action |
| --- | --- |
| K / Space | Play / pause |
| J / L | Previous / next frame while paused |
| M | Toggle video mute |
| Down / Up | Decrease / increase video volume by 5% |

The playback shortcuts can be changed under **Options > Keybinds**. Video frame stepping is approximate. Playback continues in fullscreen and fixed-image mode.

### Fixed-image mode

Press `F11` to display only the current image in a movable, resizable window that preserves its aspect ratio. Normal page navigation and zoom controls are disabled in this mode. Drag the image to move the window, double click to maximize it, or press `Esc`, `F11` or right click to exit.

Transparent media can reveal the windows behind the viewer. This behavior is enabled by default and can be disabled under **Options > Transparent background in Fixed Image mode**. Hold `Ctrl` to display a temporary window border, making transparent images easier to locate and resize. This binding is fixed.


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

Or, to compile into an executable, run one of the following scripts:

| Script | Output |
| --- | --- |
| `build.bat` | Both editions |
| `build_installer.bat` | One-directory build and setup executable |
| `build_portable.bat` | Standalone executable |

Installer builds require [Inno Setup 7](https://jrsoftware.org/isdl.php). The shared pipeline detects its compiler automatically; if necessary, set `ISCC_PATH` to the full path of `ISCC.exe`. Standalone builds do not require Inno Setup.

All scripts use the shared PyInstaller specification and write their selected outputs to `dist`. Building one edition leaves existing outputs of the other edition untouched; those files may belong to an earlier build. Local builds default to `source`; set `GALLERY_VERSION` before compilation to override it.

Run automated tests with `tests.bat`. Official releases and development builds compile both editions through GitHub Actions. Weekly and manually triggered pre-releases reuse validated development artifacts, which are retained for 14 days.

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