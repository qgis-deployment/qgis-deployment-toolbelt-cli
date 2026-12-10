# Shortcuts manager

Use this job to create shortcuts in desktop and/or start menu allowing the end-user opening QGIS with a profile.

----

## Use it

Sample job configuration in your scenario file:

```yaml
- name: Create shortcuts for profiles
  uses: shortcuts-manager
  with:
    action: create_or_restore
    include:
      - profile: conf_qgis_fr
        label: "QGIS - Conf QGIS FR"
        additional_arguments:
          - --lang fr
          - --noversioncheck
        desktop: false
        start_menu: true
        icon: "qgis_icon.ico"
      - profile: Oslandia
        label: "QGIS - Profil Oslandia"
        additional_arguments:
          - --code ~/.local/share/QGIS/QGIS3/script/qgis-constrained-settings.py
          - --noversioncheck
        desktop: true
        start_menu: true
        icon: "qgis_icon_oslandia.ico"
```

----

## Options

### action

Tell the job what to do with shortcuts:

Possible_values:

- `create`: add shortcut if not set
- `create_or_restore` (_default_): add shortcut if not set and replace eventual existing one
- `remove`: remove shortcut

> [!WARNING]
> The `remove` action is not implemented. The job logs an error and is skipped, without stopping the deployment. It's planned to remove it in future releases.
>
> To remove shortcuts targeting a profile which is not installed anymore, use the `shortcuts_orphans_manifest` and/or `shortcuts_orphans_mark` scopes of [the cleanup manager](./cleanup_manager.md).

### include

List of shortcuts to create.  
See below for the suboptions.

#### additional_arguments

Arguments to pass to QGIS executable, as a list of strings. To know what it's possible run `qgis --help` in a terminal.

#### desktop

If true, create a desktop shortcut.

Default: `false`

#### icon

Filename of the icon to use for the shortcut. The path is relative to the profile folder.

The icon is looked for in this order:

1. the `icon` set in the `profile.json` of the profile, if the file exists: it takes precedence over this option;
2. this option, searched in the installed profile folder and its subfolders;
3. this option, relative to the folder QDT is launched from.

If no icon is found, the defaut QGIS icon is used instead.

#### label

Text to display on the shortcut.

**Required**.

#### profile

Name of the profile to associate with the shortcut.

The shortcut is not created if:

- the profile is not installed in the QGIS profiles folder
- the profile name contains one of the following characters: `"`, `` ` ``, `$`, `\`, `%`.

**Required**.

#### start_menu

If true, create a shortcut in start menu.

Default: `true`

----

## How does it work

### Specify the file to use in the `profile.json`

Add the image file to the profile folder and specify the relative filepath under the `icon` attribute:

```json
{
    [...]
    "email": "qgis@oslandia.com",
    "icon": "images/qgis_icon.ico",
    [...]
}
```

### Managing different icon format for every operating system

Although Microsoft Windows is the primary focus, QDT aims to be cross-platform and must therefore handle the specific requirements of each operating system. For example, shortcuts created on the desktop or in the Start menu require icons in `.ico` format for Windows, whereas `.png` or `.svg` formats are accepted on Linux.

Since its version 0.43, QDT includes an automatic selection of the most suitable appropriate icon format based on the target operating system.
If you aim to deploy profiles with shortcuts to different operating systems, you should store your shortcut icons in different formats. Typically:

```sh
profiles/Oslandia/images/
├── qgis_icon_oslandia.ico
├── qgis_icon_oslandia.png
└── splash.png
```

To convert icons in different formats, it is recommended to use an external service such as [Vert](https://vert.framatoolbox.org/convert/) or [Convertio](https://convertio.co/fr/svg-ico/). There is also a `icon_converter.py` tool in the scripts folder of QDT. It requires a `pip install pillow` and then it's usable as a CLI:

```sh
> python scripts/icon_converter.py --help
usage: icon_converter.py [-h] {ico2png,png2ico} ...

Convert between ICO and PNG formats.

positional arguments:
  {ico2png,png2ico}
    ico2png          Convert ICO to PNG.
    png2ico          Convert PNG to ICO.

options:
  -h, --help         show this help message and exit

Examples:
  icon_converter.py ico2png input.ico
  icon_converter.py ico2png input.ico --output output.png --size 128
  icon_converter.py png2ico input.png --output output.ico
```

### QDT-managed shortcuts manifest

> Added in version 0.50.0

Every shortcut created by this job is recorded in a `.managed-shortcuts.json` file, stored in the QDT user data folder:

- `%APPDATA%/QDT` on Windows
- `$XDG_DATA_HOME/QDT` on Linux (`~/.local/share/QDT` by default)
- `~/Library/Application Support/QDT` on macOS

The path can be customized with the `QDT_SHORTCUTS_MANIFEST_PATH` environment variable (see [settings](../usage/settings.md)). For each shortcut, it keeps:

- the targeted profile folder,
- its location: `desktop` or `start_menu`,
- the QDT version that created it,
- the creation date.

This manifest lets QDT keep track of which shortcuts it actually created for profiles it installed, as opposed to shortcuts created by end-users. It's used by the `shortcuts_orphans_manifest` scope of [the cleanup manager](./cleanup_manager.md) to remove shortcuts targeting profiles which are not installed anymore. It's meant to be internally read by QDT and shouldn't be edited manually.

## Schema

```{eval-rst}
.. literalinclude:: ../schemas/scenario/jobs/shortcuts-manager.json
  :language: json
```
