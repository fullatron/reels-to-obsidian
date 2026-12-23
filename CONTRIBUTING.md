# Contributing

Bug reports and fixes are welcome.

**Reporting a bug:** run `./reels doctor`. If that doesn't solve it, open an issue with the output of `./reels report`. Please don't post other people's videos, captions or account names.

**Changing the code:** [How it works](docs/how-it-works.md) explains the parts. There is nothing to build or install beyond the setup in the README.

Run the tests before you send a change:

```sh
python3 -m unittest discover tests
node --test tests/collector.test.mjs
```

They need no Instagram, Claude account or vault. The setup test only runs on Apple silicon Macs. `tests/collector.test.mjs` needs Node.js 20 or newer.

Tests can't show that Instagram still answers the same way. If you changed `collector.js`, also try it on a real saved folder and say so in the pull request.

Please keep it small: Python's standard library only, no build step for the extension, and error messages that say what to do next.

`config.json` and `library/` are yours and are ignored by git. Never commit them.
