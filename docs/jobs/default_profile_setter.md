# Default profile setter

Use this job to set the default profile in profiles.ini file.

----

## Use it

Sample job configuration in your scenario file:

```yaml
- name: Set default profile to conf_qgis_fr
    uses: default-profile-setter
    with:
      profile: conf_qgis_fr
      force_profile_selection_policy: 1
      set_file_associations: true
```

----

## Options

### profile

Name of the profile to set as default profile.

**Required**.

### force_profile_selection_policy

Force the key `selectionPolicy` to the desired value in `profiles.ini`:

* `0`: Use last closed profile (QGIS default behavior). In out context, `profile` value may be overridden later by the user.
* `1`: Always open a specific profile. In our context, it will always open the default profile configured for this task.
* `2`: Choose at startup. In our context, the `profile` value will never be used.

Default: none, `selectionPolicy` is left unchanged in `profiles.ini` (when the file does not exist, QGIS uses `0`).

See [QGIS user profiles documentation](https://docs.qgis.org/latest/en/docs/user_manual/introduction/qgis_configuration.html#setting-user-profile) for further details.

### set_file_associations

:::{note}
Windows only. On other operating systems, the option is ignored with a warning.
:::

When `true` (default: `false`), QGIS files are associated to the QGIS executable used by QDT, so that a double-click opens them with this QGIS rather than with the last installed one:

* `.qgs` and `.qgz` project files are opened with `"<QGIS executable>" --profile "<profile folder>" "<file>"`, i.e. in the deployed profile (with `--profiles-path` if `QGIS_CUSTOM_CONFIG_PATH` is set);
* `.qpt`, `.qml` and `.qlr` files only get their QGIS icon and type name.

The QGIS executable is the one QDT uses for shortcuts: set by the `QDT_QGIS_EXE_PATH` environment variable or by the [QGIS installation finder](./qgis_installation_finder.md) job. If it does not exist, no association is written, an error is logged and previous associations to a QGIS which no longer exists are removed.

Associations are written for the current user, in `HKEY_CURRENT_USER\Software\Classes` (no administrator rights required), under QDT's own file types (`QDT.QGIS.Project`, `QDT.QGIS.LayoutTemplate`, `QDT.QGIS.LayerStyle`, `QDT.QGIS.LayerDefinition`). They take precedence over the ones written for the whole machine by QGIS installers.

:::{warning}
If the user has picked a default application for one of these extensions with the Windows "Always open with" dialog, Windows keeps this choice: QDT cannot override it and logs a warning.

Setting the option back to `false` does not remove the associations already written.
:::

----

## Schema

```{eval-rst}
.. literalinclude:: ../schemas/scenario/jobs/default-profile-setter.json
  :language: json
```
