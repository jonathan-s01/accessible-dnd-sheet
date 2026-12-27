# Accessible DnD Sheet

An accessible Dungeons & Dragons character sheet. Short pages with tabs instead of one long page. The first page lists what to add to each d20 roll.

- `public/index.html`: the whole app. `server.js`: serves it and stores each sheet as a JSON file. Neither needs anything installed besides Node.
- Sheets sync between devices through the server. Without a connection, changes wait on the device. If two devices change the same sheet, both versions are kept.
- **Edit**, at the top of every page, puts an Edit button on every value, list entry, tab and page. **Bigger**, on pages of numbers, shows them very large on one scrolling page. A blank sheet works for things other than D&D.
- Starts from D&D 2024, D&D 2014, Stormlight RPG, Ironsworn, Starforged, Fate or a blank sheet.
- **Sheet types**: set up a game once, then make as many sheets from it as you like. New sheets copy its pages, values and guides. Items in its lists become that game's library. Share one with Options > Save to a file.
- **Library** has spells, class features, feats, species, weapons, gear and magic items to look up and add to a sheet. Create and Level up show what a class gets at a level. Things typed on one sheet can be added to another.
- **Create** and **Level up** guides walk through the sheet's own values, a few at a time. They don't enforce rules. Change their steps in Options > Edit guides.
- **Update** changes health, money, slots or item counts from one place, and refills things after a rest.

## Run it

On this computer: `node server.js`, then open http://127.0.0.1:3240

On a server: put its address (`SHEETS_HOST`), the networks that may connect (`SHEETS_NETWORKS`, like `192.168.1.0/24`) and, behind a proxy, `SHEETS_PROXY` and `SHEETS_ORIGIN` in a `.env` file next to `compose.yml`, create a `data` folder owned by user 1000, then `docker compose up -d`. There is no login, so keep it on a private network. Sheets are in `data/sheets`, one earlier copy per day for 30 changed days in `data/history`, and deleted ones in `data/deleted`.

## Library text

`public/lib/` is built by `tools/build-library.py`. It holds only text whose license allows reuse with credit (Creative Commons Attribution 4.0): the D&D System Reference Documents 5.1 and 5.2.1, and the moves and assets of Ironsworn and Starforged. The required credits are in `public/lib/credits.json` and on the app's Credits page. Keep them if you share the app.

Stormlight has no open license, so its sheet has only names and formulas. Its fan content policy requires fan content to be free and to carry the notice on the Credits page. Don't add its rules text here.

## License

GNU General Public License, version 3 or later, for this project's own work. See [LICENSE](LICENSE). The text in `public/lib/` keeps its own license, described above.
