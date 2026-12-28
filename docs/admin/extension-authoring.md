# Building your own extension

Use a signed internal package to add functionality to this instance. Store and Community access are both off by default. An extension with backend code runs inside the application process. Review its source and requested permissions before you trust its signer.

## Prepare an internal package

Start from the [sample project](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Use a new identifier beginning with `local-`. Keep the identifier and signing key stable for later updates. Do not rename an installed package or reuse another publisher’s identifier.

Run these commands from the repository root in an isolated development environment. The example uses Python 3.12 and the `cryptography` package.

```bash
python scripts/extension-tools/teax.py keygen
```

Generate the key pair once. Keep the private key in a secure file outside the repository. Register only the public key in `EXTENSION_LOCAL_PUBLIC_KEYS` on the test backend. Never include a private key in an image, a bundle, a screenshot or a commit.

## Check, build and sign

Set `SIGNING_KEY_FILE` to the private key file path. For a copy of the sample, adjust the source directory and output name accordingly.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Install and test

1. Open **Admin → Extensions → Installed** on the isolated instance. Select the signed file and inspect the preview.
2. Check the identifier, version, permissions and changes to existing data before installing. Restart only the test backend if the package contains backend code.
3. Grant `ext.local-hello.view` to a test role. Verify the page with and without that permission. For updates, confirm that existing settings and data are intact.

See [trust and installation](extensions.md#self-built-extensions) and the [developer reference](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md) for the manifest, backend SDK 1.23, UI SDK 1.48, API bridges and troubleshooting.

## Publishing to the community library

Publishing is optional and separate from internal installation. The public library makes a version available 48 hours after acceptance. An administrator must enable the catalogue explicitly. A data pack can only add permitted data. Code from a publisher requires separate trust for that publisher. See [Community library](extensions.md#community-library).

Sign full extensions with your own key. The identifier `local-<publisher>--<name>` binds the package to its publisher. Ask the operator to register `<publisher>=<key>` in `EXTENSION_LOCAL_PUBLIC_KEYS` or, if page grants are enabled, share your fingerprint through an independent channel. The administrator checks it before [trusting the publisher](extensions.md#trusting-a-publisher). Authorisation and installation require separate decisions.

Check the Community configuration, key and fingerprint if signature verification fails. Withdrawal can prevent distribution through the catalogue. Removing trust prevents new installations and updates using that key. The backend verifies signatures again on restart and keeps the data of extensions it cannot load.
