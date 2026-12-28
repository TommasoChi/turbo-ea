# Créer votre propre extension

Utilisez un paquet interne signé pour ajouter des fonctionnalités à cette instance. Par défaut, l’accès à la Boutique et à la Communauté est désactivé. Une extension qui contient du code backend s’exécute dans le processus de l’application. Examinez son code source et les autorisations demandées avant de faire confiance au signataire.

## Préparer un paquet interne

Partez du [projet d’exemple](https://github.com/TommasoChi/turbo-ea/tree/main/examples/extensions/local-hello). Choisissez un nouvel identifiant commençant par `local-`. Conservez cet identifiant et la même clé de signature pour les mises à jour ultérieures. Ne renommez pas un paquet installé et ne réutilisez pas l’identifiant d’un autre publicateur.

Exécutez ces commandes à la racine du dépôt dans un environnement de développement isolé. L’exemple utilise Python 3.12 et le paquet `cryptography`.

```bash
python scripts/extension-tools/teax.py keygen
```

Générez la paire de clés une seule fois. Conservez la clé privée dans un fichier sécurisé en dehors du dépôt. Sur le backend de test, enregistrez uniquement la clé publique dans `EXTENSION_LOCAL_PUBLIC_KEYS`. N’incluez jamais de clé privée dans une image, une archive de distribution, une capture d’écran ou un commit.

## Vérifier, construire et signer le paquet

Définissez `SIGNING_KEY_FILE` sur le chemin du fichier contenant la clé privée. Si vous travaillez sur une copie de l’exemple, adaptez le répertoire source et le nom du fichier de sortie.

```bash
SRC=examples/extensions/local-hello
python scripts/extension-tools/teax.py lint "$SRC"
python -m pip wheel --no-deps -w "$SRC/wheels" "$SRC/backend"
python scripts/extension-tools/teax.py pack "$SRC" --key-file "$SIGNING_KEY_FILE" --out local-hello-1.0.0.teax
```

## Installer et tester

1. Sur l’instance isolée, ouvrez **Admin → Extensions → Installées**. Sélectionnez le fichier signé et examinez l’aperçu.
2. Avant l’installation, vérifiez l’identifiant, la version, les autorisations et les modifications apportées aux données existantes. Si le paquet contient du code backend, redémarrez uniquement le backend de test.
3. Accordez l’autorisation `ext.local-hello.view` à un rôle de test. Vérifiez la page avec et sans cette autorisation. Lors des mises à jour, vérifiez que les paramètres et les données existants sont intacts.

Consultez les sections [Confiance et installation](extensions.md#self-built-extensions) et [Référence pour les développeurs](https://github.com/TommasoChi/turbo-ea/blob/main/scripts/extension-tools/AUTHORING.md) pour en savoir plus sur le manifeste, le SDK backend 1.23, le SDK UI 1.48, les passerelles API et le dépannage.

## Publier dans la bibliothèque communautaire {: #publishing-to-the-community-library }

La publication est facultative et indépendante de l’installation interne. La bibliothèque publique met chaque version à disposition 48 heures après son acceptation. Un administrateur doit activer explicitement le catalogue. Un paquet de données peut uniquement ajouter des données autorisées. Pour utiliser le code d’un publicateur, vous devez accorder votre confiance à ce publicateur séparément. Voir [Bibliothèque communautaire](extensions.md#community-library).

Signez les extensions complètes avec votre propre clé. L’identifiant `local-<publisher>--<name>` lie le paquet à son éditeur. Demandez à l’opérateur d’inscrire `<publisher>=<key>` dans `EXTENSION_LOCAL_PUBLIC_KEYS` ou, si les autorisations depuis la page sont activées, partagez votre empreinte par un canal indépendant. L’administrateur la vérifie avant [d’approuver l’éditeur](extensions.md#trusting-a-publisher). L’autorisation et l’installation exigent des décisions distinctes.

Si la vérification de signature échoue, vérifiez la configuration Community, la clé et l’empreinte. Un retrait peut empêcher la distribution par le catalogue. Le retrait de confiance empêche les nouvelles installations et mises à jour avec cette clé. Au redémarrage, le backend vérifie à nouveau les signatures et conserve les données des extensions qu’il ne peut pas charger.
