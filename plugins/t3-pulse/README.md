# T3 Pulse

A user-installed Cra live folder for local T3 Code v2 on macOS. Requires Python 3.9+
and the standard T3 data directory. Run `python3 install.py`, click **Reload Plugins**
in Cra’s plugin settings and use **New T3 Pulse Folder** in the command bar.
Run `python3 -B -m unittest` from this directory for the fixture test.

The folder requests a 15-second refresh while Cra is active. Cra controls scheduling
and may retain departed items for two minutes. Filter by project or state in the folder
menu. Orange means waiting or pending input, green running, blue queued or starting,
and red failed within the hour. Recent completions are opt-in. Select a row for
duration and provider. The page checks every ten seconds until the run ends.

A per-user LaunchAgent reads run metadata from the private T3 v2 SQLite schema
in read-only mode. Schema changes may require updates. The helper listens only on
127.0.0.1 port 47381. The installed script contains a random feed key. Keep it private.
Thread links grant access to individual status pages on this Mac. Titles and links
become Cra sidebar data and may sync with Cra. No T3 credentials are required.

To uninstall, remove the folder and plugin in Cra, then run:

```sh
launchctl bootout "gui/$(id -u)/local.t3-pulse"
rm "$HOME/Library/LaunchAgents/local.t3-pulse.plist"
rm "$HOME/Library/Application Support/T3 Pulse/"{key,pulse.py}
rmdir "$HOME/Library/Application Support/T3 Pulse"
```
