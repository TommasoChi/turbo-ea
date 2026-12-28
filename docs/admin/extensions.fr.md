# Extensions

La Boutique et la Communauté sont désactivées par défaut, y compris pour l’installation manuelle de paquets externes. Installez les paquets internes signés et fiables dans les extensions installées. Les instructions des catalogues concernent les canaux activés.

| Canaux activés | Onglet à utiliser |
|---|---|
| Aucun (par défaut) | Utilisez **Installées** pour les paquets internes signés. |
| Communauté seule | **Communauté** se trouve sous **Installées**. L’onglet Boutique reste masqué. |
| Boutique seule | Utilisez **Boutique** pour les paquets du fournisseur et **Installées** pour gérer les installations. |
| Les deux | Consultez **Communauté** sous **Boutique** et gérez les publicateurs sous **Installées**. |

L’opérateur active la Communauté avec `EXTENSION_COMMUNITY_URL`. La Boutique exige une version compilée avec un catalogue configuré. Dans AREA, `EXTENSION_STORE_URL` est une constante vide du code. Activer un canal ne change rien à l’autre. Le téléversement de paquets externes exige aussi l’activation de leur canal de distribution. Les clés de signature internes restent distinctes.

[Extensions internes signées](extension-authoring.md)

## Fonctionnement de la confiance

Deux vérifications indépendantes protègent votre instance :

1. **Provenance (signature).** Chaque paquet porte une signature Ed25519. Turbo EA la vérifie au téléversement *et à nouveau à chaque démarrage du backend*. Chaque extension provient de l'une de quatre origines, et chaque origine a son propre signataire et sa propre forme de clé d'extension :

    | Origine | Signée par | Clé de l'extension |
    |---|---|---|
    | **Boutique** | les clés de l'éditeur intégrées à Turbo EA | aucune des formes ci-dessous |
    | **Auto-construite** | une clé d'opérateur listée dans le paramètre backend `EXTENSION_LOCAL_PUBLIC_KEYS` (vide tant que vous ne la remplissez pas) | commence par `local-` et ne contient pas `--` |
    | **Tiers** (une extension complète de la [bibliothèque communautaire](#community-library)) | la clé de son auteur, dès que vous [faites confiance à ce publicateur](#trusting-a-publisher) sur cette page ou sur le serveur | `local-<publisher>--<name>` |
    | **Communauté** (un pack de données seules de la bibliothèque communautaire) | la clé de la bibliothèque communautaire, intégrée aux versions de Turbo EA qui proposent des packs de données seules | `community-<publisher>--<name>` |

    La clé de l'extension doit correspondre au signataire, dans les deux sens : une clé d'une forme est refusée de tout autre signataire. La clé d'un publicateur ne signe que les extensions de ce publicateur, vos propres clés d'opérateur n'en signent jamais aucune, et la clé de la bibliothèque communautaire ne signe que des packs de données seules. Les paquets non signés ou altérés, les paquets signés par toute autre clé et les paquets qui enfreignent cette règle sont refusés. Une extension qui s'installe est exactement ce que son signataire a construit.
2. **Activation (licence), pour une extension payante.** Une extension gratuite, ce qui inclut toute extension auto-construite, tierce ou communautaire, s'exécute dès qu'elle est installée. Une extension vendue ne s'exécute que tant qu'un fichier de licence signé liste un droit utilisable pour elle. Chaque droit a sa propre expiration. Les licences sont **liées à l'ID de votre instance** : une licence émise pour une autre instance est refusée. Seules les clés de l'éditeur peuvent signer une licence : les clés d'opérateur, les clés de publicateur et la clé de la bibliothèque communautaire ne le peuvent jamais.

   Le fichier de licence collé est stocké chiffré avec le `SECRET_KEY` de votre instance. Si vous changez `SECRET_KEY`, ou si vous restaurez une sauvegarde de la base sur un hôte configuré avec une clé différente, chaque extension payante affiche *La licence enregistrée n'a pas pu être déchiffrée* et se met en pause jusqu'à ce que vous colliez à nouveau son fichier de licence ; aucune donnée d'extension n'est modifiée.

Lorsque cette page dit qu'une extension doit être *licenciée*, cela signifie qu'elle dispose d'un droit utilisable. Une extension gratuite, auto-construite, tierce ou communautaire en a toujours un ; une extension payante en a un tant que sa licence est en cours ou dans sa période de grâce.

## Extensions gratuites

Une extension **gratuite** ne requiert aucune licence. Elle s'installe et s'exécute immédiatement : il n'y a ni étape d'achat ni fichier de licence à coller. Les actions **Acheter** et **Renouveler** sont masquées pour elles. Une étiquette **Gratuit** les signale dans les onglets Boutique et Installées uniquement tant qu'un élément de votre instance ou de la Boutique nécessite une licence ; lorsque toutes les extensions sont gratuites, une étiquette sur chacune n'apprendrait rien, donc aucune n'est affichée. La vérification de signature s'applique exactement comme pour les extensions payantes : la provenance est donc garantie dans tous les cas. Comme elles ne nécessitent aucun droit, les extensions gratuites n'expirent jamais et n'entrent jamais en délai de grâce.

Les versions sous licence la conservent jusqu’au passage à une version gratuite.

## Extensions auto-construites {: #self-built-extensions }

Votre organisation peut construire une extension pour sa propre instance Turbo EA et la signer avec sa propre clé. Turbo EA n'intervient pas : vous la construisez, la signez et l'installez vous-même. L'ingénieur qui la construit suit le [guide de création d'extensions](extension-authoring.md) ; un petit exemple fonctionnel se trouve dans [`examples/extensions/local-hello`](https://github.com/vincentmakes/turbo-ea/tree/main/examples/extensions/local-hello) dans le dépôt.

### Ce qu'elle peut faire, et le risque que vous prenez {: #what-it-can-do-and-the-risk-you-take }

Une extension auto-construite peut faire tout ce que peut faire une extension de la Boutique : ajouter des champs et des sous-types aux types de fiches, livrer du contenu, ajouter des pages, des panneaux de fiche et d'autres éléments d'interface, exécuter des routes backend et des tâches planifiées, et déclarer n'importe quel grant d'accès aux données.

C'est aussi le risque. Lisez ceci avant de l'activer :

- **Le code backend s'exécute dans le backend de Turbo EA.** Il est importé dans le processus du backend et a la même portée que le code de Turbo EA lui-même : la base de données, les secrets de l'instance et le réseau.
- **Le code d'interface s'exécute dans la session de navigateur de chaque utilisateur connecté**, avec les accès de cet utilisateur.
- **Limiter une extension au SDK est une convention, pas un bac à sable.** `teax lint` signale un import backend d'éléments internes de Turbo EA autres que le SDK, mais rien n'empêche à l'exécution un code de le faire.
- **Turbo EA n'examine pas, ne prend pas en charge et ne garantit pas les extensions auto-construites.** Une mise à niveau de Turbo EA peut casser une extension qui sort du SDK.

N'installez que du code que vous seriez prêt à exécuter comme partie de Turbo EA lui-même.

### L'activer {: #enabling-it }

L'enregistrement d'une clé est un paramètre d'opérateur, volontairement pas quelque chose qu'un administrateur peut activer dans l'application : celui qui contrôle la clé peut exécuter du code sur le serveur.

1. Générez une paire de clés avec `python scripts/extension-tools/teax.py keygen`. Gardez secrète la `TEAX_PRIVATE_KEY` affichée ; elle signe vos paquets.
2. Définissez la variable d'environnement du backend `EXTENSION_LOCAL_PUBLIC_KEYS` avec la `TEAX_PUBLIC_KEY` affichée. Séparez plusieurs clés par des virgules ou des espaces. Avec Docker Compose, ajoutez-la à votre `.env` (le fichier compose la transmet au backend) ; avec Helm, définissez-la sous `backend.extraEnv`.
3. Recréez le backend avec l’environnement mis à jour.

Une entrée qui n'est pas une clé publique valide, ou qui est l'une des clés de l'éditeur, est ignorée et consignée une fois.

### Les règles

- **La clé de l'extension doit commencer par `local-`** (par exemple `local-risk-sync`). Turbo EA exige ce préfixe sur tout paquet signé avec une clé de `EXTENSION_LOCAL_PUBLIC_KEYS`, et le refuse sur un paquet signé par l'éditeur. Il le vérifie à l'installation et de nouveau à chaque démarrage du backend. Une extension auto-construite ne peut donc jamais remplacer, mettre à jour ni se faire passer pour une extension de la Boutique. Une clé contenant `--`, comme `local-alice--sync`, est réservée au publicateur qu'elle nomme : vos propres clés ne la signent jamais, même si vous n'avez pas fait confiance à ce publicateur.
- **Aucune licence n'est nécessaire.** Une extension `local-` s'exécute dès son installation.
- **Elle s'installe depuis un fichier.** Téléversez le `.teax` avec **Installer depuis un fichier…** dans l'onglet Installées. Elle n'apparaît jamais dans la Boutique, et la Boutique ne peut pas installer une clé `local-`.
- **Vos clés ne signent que des extensions.** Elles ne servent jamais à vérifier une licence.

Dans l'onglet Installées, une extension auto-construite porte une pastille **Auto-construite**. Son infobulle indique *Créée et signée par votre propre organisation. Non créée ni examinée par Turbo EA.*

### Retirer une clé {: #removing-a-key }

Si vous retirez une clé de `EXTENSION_LOCAL_PUBLIC_KEYS`, les extensions qu'elle a signées échouent à leur vérification de signature au prochain démarrage du backend. Elles sont marquées comme en échec et ne sont pas chargées ; l'erreur s'affiche dans l'onglet Installées. Leurs données, tables et valeurs de fiches sont conservées. Remettez la clé et recréez le backend avec l’environnement mis à jour, et elles se chargent de nouveau.

## Bibliothèque communautaire {: #community-library }

La **bibliothèque communautaire** est l'endroit où les utilisateurs de Turbo EA partagent les extensions qu'ils créent. C'est un dépôt GitHub public, [turbo-ea-community-extensions](https://github.com/vincentmakes/turbo-ea-community-extensions), et ses extensions sont listées dans la section **Communauté** dans l’onglet indiqué dans le tableau ci-dessus, sous l'avis *Ces extensions sont partagées par d'autres utilisateurs de Turbo EA. Elles ne sont ni créées ni vérifiées par Turbo EA : installez-les à vos propres risques.*

Ce qu'est la bibliothèque, et ce qu'elle n'est pas :

- **C'est un endroit où les auteurs publient leur propre travail.** Des contrôles automatisés s'exécutent à chaque soumission. Personne chez Turbo EA ne vérifie, ne teste, ne prend en charge ni ne garantit ce qui y est publié.
- **Ce n'est pas la Boutique.** Les extensions de la Boutique sont créées et signées par Turbo EA. La Boutique ne liste jamais une extension communautaire, et la section Communauté ne liste jamais une extension de la Boutique.
- **Chaque extension qu'elle contient appartient au compte GitHub qui l'a publiée en premier.** Seul ce compte peut en publier une nouvelle version.

Pour partager une extension de votre cru, voir [Publier dans la bibliothèque communautaire](extension-authoring.md#publishing-to-the-community-library) dans le guide de création.

### Les deux types d'extensions communautaires

Chaque entrée porte l'une de deux pastilles.

**Ajoute uniquement des données.** Un pack de données enrichit votre métamodèle et votre inventaire : types de fiches, types de relations, rôles de parties prenantes, principes, réglementations de conformité, types de ressources, groupes de tags, tags, fiches, relations, ainsi que des champs et sous-types supplémentaires sur des types de fiches existants. La bibliothèque vérifie et publie ces packs automatiquement et les signe avec sa propre clé. Turbo EA ne s'appuie pas sur ces contrôles : il applique lui-même les limites suivantes à l'installation du pack, et revérifie les fichiers du pack à chaque démarrage du backend.

- **Il ne peut pas exécuter de code.** Un pack qui contient du code backend ou d'interface, ou tout fichier autre que ses données et un fichier readme, changelog ou licence, est refusé.
- **Il ne fait qu'ajouter.** Si son installation modifiait quoi que ce soit qui existe déjà sur votre instance, comme un type de fiche, une fiche ou un tag, l'installation est refusée et rien n'est écrit. Une ligne identique à une que vous avez déjà est acceptée : installer deux fois le même pack ne change donc rien.
- **Il ne peut rien rattacher à vos propres données.** Ses relations et ses tags ne peuvent relier que des fiches et des groupes de tags que le pack apporte lui-même, et une fiche qu'il ajoute ne peut se trouver que sous une fiche parente que le pack apporte lui-même.
- **Il n'embarque ni calculs ni enquêtes.** Un calcul réécrit des valeurs sur des fiches existantes, et une enquête s'adresse à des personnes.
- **Les champs qu'il ajoute à des types de fiches existants n'utilisent que les types de champs intégrés.**

Une version de Turbo EA qui ne contient pas la clé de la bibliothèque communautaire ne propose aucun pack de données : la section Communauté ne liste alors que des extensions complètes, et un pack de données est refusé si vous le téléversez comme fichier.

**Extension complète.** Une extension complète peut faire tout ce que peut faire une extension Turbo EA : exécuter du code backend, ajouter des pages et d'autres éléments d'interface, utiliser chaque [autorisation d'accès aux données](#data-access-grants) et modifier des données par ce biais. Elle a exactement la portée d'une [extension auto-construite](#self-built-extensions), et les mêmes risques. Son auteur la signe avec sa propre clé ; la bibliothèque n'en signe jamais. Votre instance n'installe une extension complète qu'une fois que son publicateur est [de confiance](#trusting-a-publisher). Jusque-là, sa vignette propose **Faire confiance au publicateur…** au lieu de **Installer**.

### Installer une extension communautaire

Toute personne dont le rôle accorde `admin.manage_extensions` peut installer depuis la section Communauté.

1. Ouvrez **Admin → Extensions**, choisissez **Boutique** si disponible ou **Installées** sinon et faites défiler jusqu'à **Communauté**. Cliquez sur une vignette pour voir la description de l'extension, son **Publicateur**, sa **Version**, ce qu'elle **Contient**, sa **Taille**, sa date de publication (**Publiée**) et la version de Turbo EA qu'elle **Nécessite**, avec un lien **Source** vers ses fichiers dans la bibliothèque et un lien **Signaler** pour signaler un problème.
2. Appuyez sur **Installer**. Une confirmation indique qui a partagé l'extension et ce qu'elle peut faire. Cochez *Je comprends que cette extension n'est ni créée ni vérifiée par Turbo EA et je l'installe à mes propres risques.* puis appuyez sur **Continuer vers l'aperçu**.
3. Turbo EA télécharge l'extension, vérifie que le fichier est exactement celui que la bibliothèque liste, vérifie sa signature et ouvre la boîte de dialogue d'installation avec un aperçu de tout ce qu'elle ajouterait. Rien n'est encore écrit.
4. Examinez l'aperçu et appuyez sur **Installer l'extension**. Une installation depuis la Boutique peut s'appliquer en un clic ; une installation communautaire s'arrête toujours sur l'aperçu.

Une vignette affiche **Nécessite un Turbo EA plus récent** lorsque l'extension exige une version plus récente que la vôtre, et **La clé ne correspond pas** dans le cas décrit sous [L'empreinte de la clé](#the-key-fingerprint).

Si la Communauté est activée, **Installer depuis un fichier…** accepte aussi les paquets communautaires signés admissibles. Le téléversement ne permet pas de contourner les contrôles de distribution ou de signature.

### Faire confiance à un publicateur {: #trusting-a-publisher }

Un publicateur de confiance peut signer du code susceptible de s’exécuter sur votre serveur. Pour accorder la confiance depuis la page, l’opérateur doit activer cette option et configurer un catalogue communautaire accessible. Il faut les deux permissions **Gérer les extensions** (`admin.manage_extensions`) pour ouvrir la page et **Faire confiance aux publicateurs d'extensions** (`admin.trust_extension_publishers`) pour modifier la confiance. Par défaut, seul le rôle Admin intégré possède la seconde. La permission de gestion seule permet d’examiner la clé et de demander une approbation.

1. Sur la vignette de l'extension complète ou dans ses détails, appuyez sur **Faire confiance au publicateur…**. La boîte de dialogue affiche le publicateur, l'**Empreinte de la clé** et un avertissement sur ce que signifie cette confiance.
2. Vérifiez l'empreinte (voir [ci-dessous](#the-key-fingerprint)).
3. Appuyez sur **Faire confiance et installer**. Turbo EA relit la bibliothèque et ne fait confiance au publicateur que si la clé qui y est listée a toujours l'empreinte qui vous a été montrée.
4. L'aperçu d'installation habituel s'ouvre. Examinez-le et appuyez sur **Installer l'extension**. Rien n'est installé avant cela.

Faire confiance à un publicateur ne nécessite aucun redémarrage. Une extension qui contient du code backend nécessite toujours un redémarrage du backend après son installation, comme toute extension avec du code backend. Lorsque l'extension exige une version de Turbo EA plus récente que la vôtre, le bouton affiche **Faire confiance au publicateur** et rien n'est installé.

![Confirmation du publicateur et empreinte de la clé](../assets/img/fr/93c_confirmation_editeur.png)

Vous faites confiance à une clé, pas à une seule extension. **Toute extension que ce publicateur signe, et toute version ultérieure de celle-ci, peut ensuite être installée sur votre instance**, avec l'accès indiqué dans son aperçu d'installation. Vous voyez toujours l'aperçu de chaque version avant qu'elle soit appliquée, mais personne chez Turbo EA ne l'a vérifiée. La clé est limitée à ce publicateur : elle ne signe que des extensions nommées `local-<publisher>--<name>`, et jamais une extension de la Boutique, une extension auto-construite, l'extension d'un autre publicateur ni une licence.

Sur la page, seuls les publicateurs listés dans la bibliothèque communautaire peuvent obtenir votre confiance, avec la clé que la bibliothèque liste pour eux. Personne ne peut y saisir ni y coller une clé. Les clés de vos propres [extensions auto-construites](#enabling-it) se définissent toujours sur le serveur. Il n'est pas possible, depuis la page, d'accorder une nouvelle confiance à un publicateur ou à une extension que la bibliothèque a [retirés](#withdrawn-extensions).

Chaque fois qu'un publicateur reçoit la confiance ou est retiré sur la page, le [Journal de sécurité et d'administration](audit-log.md) l'enregistre avec l'auteur de l'action. Une tentative refusée parce que la clé avait changé ou ne peut pas être de confiance est également enregistrée.

### Faire confiance à un publicateur sur le serveur {: #trusting-a-publisher-on-the-server }

La personne qui exploite votre déploiement peut aussi faire confiance à un publicateur dans la variable d'environnement du backend `EXTENSION_LOCAL_PUBLIC_KEYS`, avec une entrée de la forme `<publisher>=<key>`. Utilisez cette méthode lorsque l'instance ne peut pas joindre la bibliothèque communautaire, ou lorsque [la confiance sur la page est désactivée](#switching-in-app-trust-off) : la boîte de dialogue **Faire confiance au publicateur…** affiche l’entrée exacte pour un élément visible du catalogue, avec un bouton **Copier**.

1. Ajoutez l'entrée à la variable. Séparez plusieurs entrées par des virgules ; les clés déjà listées pour vos extensions auto-construites restent inchangées. Avec Docker Compose, modifiez votre `.env` ; avec Helm, définissez-la sous `backend.extraEnv`.
2. Recréez le backend avec l’environnement mis à jour. Si l’entrée du catalogue est visible et compatible, la vignette propose maintenant **Installer**.

Une entrée qui n'est pas une clé valide, qui répète une clé déjà listée ou qui nomme un publicateur une seconde fois est ignorée, et le journal du backend l'indique une seule fois. Les deux méthodes fonctionnent côte à côte.

Pour un publicateur de confiance aux deux endroits, c'est l'entrée du serveur qui compte : le prochain démarrage du backend abandonne la confiance accordée sur la page et l'enregistre dans le [Journal de sécurité et d'administration](audit-log.md). Supprimer plus tard l'entrée du serveur met donc réellement fin à la confiance accordée à ce publicateur. Tant qu'une entrée y nomme un publicateur, même si ce n'est pas une clé valide, il n'est pas possible de lui faire confiance sur la page.

### Retirer un publicateur de confiance {: #removing-a-trusted-publisher }

Sous **Installées** → **Publicateurs de confiance**, vérifiez pour chaque publicateur effectivement approuvé l’empreinte de sa clé, la source et les extensions associées. Si la confiance depuis la page est désactivée, seules les entrées du serveur apparaissent.

Pour cesser de faire confiance à un publicateur auquel la confiance a été accordée sur la page, appuyez sur **Retirer**. Cela nécessite la même permission que pour accorder la confiance. Un publicateur défini sur le serveur ne peut être retiré que là : supprimez l'entrée de `EXTENSION_LOCAL_PUBLIC_KEYS` et recréez le backend avec l’environnement mis à jour.

Le retrait bloque les nouvelles installations et mises à jour signées par ce publicateur, même après l’aperçu. Le code déjà chargé peut continuer à fonctionner jusqu’au prochain redémarrage du backend. Les extensions désactivées ou en attente de premier chargement peuvent déjà être inactives. Au redémarrage, le backend refuse le code non approuvé et conserve ses données.

L'onglet Installées signale chaque extension installée dont le publicateur n'est plus de confiance. Si vous changez d'avis, appuyez sur **Faire confiance au publicateur…** sur la vignette de l'extension dans la section Communauté : si la confiance est rétablie avant le prochain redémarrage, l'extension continue de se charger. Après un redémarrage qui ne l'a pas chargée, faites de nouveau confiance au publicateur et redémarrez le backend une fois de plus.

### L'empreinte de la clé {: #the-key-fingerprint }

L'empreinte est un court résumé de la clé du publicateur (son hachage SHA-256, affiché en groupes de quatre caractères). Elle vous permet de vérifier que la clé à laquelle vous allez faire confiance est bien celle que le publicateur utilise vraiment, sans comparer la longue clé elle-même. Si vous connaissez le publicateur, demandez-lui son empreinte par un autre canal que la bibliothèque et comparez les deux.

Une vignette affiche **La clé ne correspond pas** lorsque la bibliothèque liste pour un publicateur une clé différente de celle à laquelle votre instance fait confiance : le publicateur a changé de clé, ou la clé listée n'est pas la sienne. Rien de ce publicateur ne peut être installé ni mis à jour depuis la bibliothèque tant que ce point n'est pas réglé. Turbo EA ne remplace jamais de lui-même la clé de confiance. Vérifiez d'abord auprès du publicateur, puis :

- **Si la confiance a été accordée au publicateur sur la page**, appuyez sur **Retirer** sous **Publicateurs de confiance** dans l'onglet Installées, puis faites confiance à la nouvelle clé depuis la vignette de l'extension.
- **Si le publicateur est défini sur le serveur**, l'opérateur remplace l'entrée dans `EXTENSION_LOCAL_PUBLIC_KEYS` et recrée le backend avec l’environnement mis à jour.

Les extensions installées que l'ancienne clé avait signées échouent à la vérification au prochain redémarrage, jusqu'à ce que vous installiez leurs versions signées avec la nouvelle clé.

### Désactiver la confiance dans l'application {: #switching-in-app-trust-off }

`EXTENSION_IN_APP_PUBLISHER_TRUST` vaut `false` par défaut. Pour permettre les approbations sur la page, définissez explicitement cette variable sur `true` dans l’environnement du backend ou via `backend.extraEnv` dans Helm. Recréez le backend après toute modification de l’environnement.

Pour revenir à la confiance gérée exclusivement sur le serveur, réglez la variable sur `false` et recréez le backend.

- Le bouton **Faire confiance et installer** disparaît, et la boîte de dialogue affiche à la place l'[entrée à ajouter sur le serveur](#trusting-a-publisher-on-the-server).
- Les publicateurs auxquels la confiance a été accordée sur la page ne sont plus de confiance. Leurs extensions échouent à la vérification de signature lors de ce démarrage et ne sont pas chargées ; leurs données sont conservées.
- Les publicateurs définis dans `EXTENSION_LOCAL_PUBLIC_KEYS` ne sont pas concernés.

La désactivation conserve les approbations admissibles accordées sur la page. La réactivation les rétablit sauf si l’opérateur les a retirées ou si une clé du serveur les a remplacées. Même lorsque l’option est désactivée, un utilisateur autorisé peut supprimer une approbation enregistrée avec `DELETE /api/v1/admin/extensions/community/publishers/{publisher}`. Seul l’opérateur peut retirer une clé du serveur.

### Où est conservée la liste des publicateurs de confiance {: #where-the-list-of-trusted-publishers-is-kept }

Les publicateurs auxquels la confiance a été accordée sur la page sont conservés dans un fichier sur le volume de données du backend, `data/extension_trust/publishers.json`, chiffré avec une clé dérivée du `SECRET_KEY` de votre instance. Ils ne sont pas dans la base de données. Cela signifie que :

- Ni l’importation d’un espace de travail ni la restauration de la seule base de données ne peuvent accorder la confiance.
- Pour restaurer la même instance, récupérez le fichier scellé sur le volume de données et la valeur d’origine de `SECRET_KEY` dans le coffre de secrets séparé.
- En l’absence du fichier, le backend démarre sans approbations accordées sur la page. Si le fichier est illisible ou si la clé a changé, le backend ignore les approbations et bloque les modifications pour protéger le fichier. Récupérez le fichier et le secret d’origine. Si cela est impossible, sauvegardez le fichier illisible et déplacez-le avant d’approuver de nouveau explicitement les publicateurs.

### Mises à jour

Lorsque la bibliothèque publie une version plus récente d'une extension que vous avez installée, sa vignette affiche **Installée *version* · mise à jour disponible** et son bouton indique **Mettre à jour vers *version***. Une mise à jour passe par la même confirmation et le même aperçu qu'une première installation. La mise à jour d'un pack de données ne peut elle aussi qu'ajouter, si bien qu'elle ne modifie jamais ce qu'une version antérieure a déposé sur votre instance.

Seul le compte GitHub qui a publié une extension en premier peut en publier une nouvelle version. La bibliothèque rend une nouvelle extension ou une nouvelle version disponible 48 heures après son acceptation. Turbo EA n'envoie pas de notification lorsqu'une extension communautaire a une version plus récente : ouvrez la section Communauté pour la voir.

### Extensions retirées {: #withdrawn-extensions }

La bibliothèque peut retirer une extension, certaines de ses versions, ou tout ce qu'un publicateur a publié, et indique un motif. Une extension retirée disparaît de la section Communauté et ne peut plus être installée ni mise à jour depuis celle-ci. Une fois que votre instance a lu la liste de la bibliothèque, un paquet de données retiré est aussi refusé depuis un fichier ; une extension complète téléversée comme fichier ne l'est pas, car c'est vous qui décidez à quels publicateurs vous faites confiance.

Lorsqu'une extension retirée est installée, sa ligne dans l'onglet Installées affiche *Retirée de la bibliothèque communautaire. Elle continue de fonctionner ici ; envisagez de la désactiver ou de la désinstaller.* suivi du motif. **Turbo EA ne la désactive jamais à votre place** : c'est à vous de décider de la conserver, de la désactiver ou de la désinstaller.

Une fois par jour, tant qu'une extension communautaire ou tierce est installée, l'instance lit la liste des retraits de la bibliothèque. Lorsqu'une extension que vous exécutez a été retirée, toute personne dont le rôle accorde `admin.manage_extensions` reçoit une notification dans la cloche pour cette version, sous le type **Mise à jour d'extension disponible**. Cette vérification s'exécute avec la vérification quotidienne de la Boutique et se désactive avec elle, sous [Admin → Paramètres → Notifications de mise à jour](settings.md#update-notifications).

### Extensions communautaires dans l'onglet Installées

Un pack de données porte une pastille **Communauté · *publicateur***, et une extension complète une pastille **Tiers · *publicateur***. Survolez la pastille pour lire d'où vient l'extension et qu'elle n'a été ni créée ni vérifiée par Turbo EA. Aucun des deux types ne nécessite de licence.

Désactiver ou désinstaller un pack de données retire les champs qu'il a ajoutés aux types de fiches existants (leurs valeurs restent sur les fiches, comme pour toute extension). Contrairement aux autres extensions, il ne masque **pas** les types de fiches que son contenu a apportés : ces types de fiches, ainsi que les fiches, tags et relations qu'il a ajoutés, restent tels quels. Supprimez-les vous-même si vous n'en voulez plus.

### Désactiver la section

La Communauté et la Boutique fonctionnent indépendamment. Désactiver la Communauté bloque les nouvelles installations et mises à jour de paquets communautaires, y compris par téléversement.

- **Pour désactiver la section**, donnez-lui une valeur vide (`EXTENSION_COMMUNITY_URL=` dans votre `.env` avec Docker Compose, une valeur vide sous `backend.extraEnv` avec Helm) et recréez le backend avec l’environnement mis à jour. La section Communauté disparaît, la vérification quotidienne des extensions retirées s'arrête et l'instance ne contacte plus la bibliothèque. Les extensions que vous avez installées continuent de fonctionner.
- **Pour utiliser une copie de la bibliothèque**, donnez-lui l'adresse du `index.json` de cette copie. Les liens **Source** et **Signaler** ne sont alors pas affichés.

### Ce qui reste à vos propres risques

- **Les contrôles automatisés ne prouvent pas qu'une extension est sûre.** Les contrôles de la bibliothèque et les limites propres à Turbo EA détectent les problèmes connus. Ils ne peuvent pas vous dire ce que fera le code d'une extension complète, ni si les données ajoutées par un pack sont correctes.
- **Faire confiance à un publicateur, c'est aussi faire confiance à ses versions futures**, tant qu'il figure sous **Publicateurs de confiance**.
- **Une extension complète comporte tous les risques d'une [extension auto-construite](#what-it-can-do-and-the-risk-you-take)**, écrite par quelqu'un en dehors de votre organisation.
- **Un pack de données ne peut ni exécuter de code ni modifier vos données existantes, mais il peut ajouter des éléments dont vous ne voulez pas.** Lisez l'aperçu avant d'appuyer sur **Installer l'extension**.
- **Désinstaller un pack de données ne supprime pas ce qu'il a ajouté.**

## L'ID de votre instance

Chaque installation génère une seule fois un **ID d'instance** unique (`TEA-XXXX-XXXX-XXXX`), affiché en haut d'Admin → Extensions avec un bouton de copie. Vous n'en avez besoin que pour une extension payante ou une licence qui vous est délivrée. C'est votre identité de licence : indiquez-le lors de l'achat (la Boutique intégrée l'envoie automatiquement ; le paiement de la boutique en ligne le demande) afin que chaque extension achetée pour cette instance — par n'importe quel administrateur, sous n'importe quelle adresse e-mail — aboutisse dans une licence unique combinée. Il identifie seulement votre instance ; ce n'est jamais un identifiant secret, vous pouvez donc le partager sans risque avec votre fournisseur.

![Extensions — onglet Installées avec l'identifiant d'instance](../assets/img/fr/93a_admin_extensions_installees.png)

L'ID voyage avec un transfert d'espace de travail : une migration vers un nouvel hôte conserve donc une licence valide. Les extensions installées, elles, ne voyagent pas : un bundle d'espace de travail contient les champs, les valeurs et les calculs ajoutés par une extension, mais pas l'extension elle-même ; sur le nouvel hôte, ses fiches semblent donc complètes alors que la Boutique propose **Installer**. Réinstallez-y chaque extension (et collez de nouveau la licence pour une extension payante ; téléversez de nouveau une extension auto-construite et enregistrez sa clé dans `EXTENSION_LOCAL_PUBLIC_KEYS` sur le nouvel hôte ; pour une extension tierce, [faites de nouveau confiance à son publicateur](#trusting-a-publisher)) — l'import de l'espace de travail liste les extensions détectées que le nouvel hôte n'a pas installées. Après une **réinstallation complète**, l'instance reçoit un nouvel ID — demandez à votre fournisseur de réémettre votre licence pour celui-ci (un simple « re-key » de son côté).

## L'onglet Boutique

Lorsqu’il est activé, l’onglet **Boutique** liste les extensions publiées par le fournisseur sous forme de grille de tuiles compactes — logo, nom, état (version installée, état de licence ou **Gratuit** lorsque l'étiquette s'applique) et prix. Le prix d'une offre gratuite suit l'étiquette **Gratuit** : il n'est affiché que tant qu'un élément de votre instance ou de la Boutique nécessite une licence. Cliquez sur une tuile pour ouvrir une grande fenêtre de détails : d'un côté une galerie de captures d'écran — parcourez-la avec les flèches ou les vignettes, cliquez sur une capture pour l'afficher en taille réelle — et, à côté, la description complète, les étiquettes de catégorie, les crédits de source et de licence et les actions. Lorsque la boutique publie des notes de version pour l'extension, les deux versions les plus récentes apparaissent sous **Nouveautés**, avec un lien **Journal des modifications complet** vers la page de l'extension sur la boutique. Les extensions sans visuel affichent une tuile générée portant leurs initiales.

![Extensions — onglet Boutique](../assets/img/fr/93_admin_extensions_boutique.png)

Une offre gratuite propose uniquement **Installer**. Les actions Acheter, formule et essai ci-dessous n'apparaissent que sur une offre vendue.

- **Acheter** ouvre la page de paiement dans un nouvel onglet du navigateur. Dès que le paiement est confirmé, votre licence s'applique automatiquement (une copie arrive aussi par e-mail).
- **Acheter** est proposé dès qu'aucun abonnement ne renouvelle l'extension pour vous : lorsque vous ne détenez aucune licence pour elle, pendant et après un essai, et aussi lorsque vous détenez une licence avec date de fin qui vous a été délivrée directement (une licence d'évaluation ou hors ligne) — avant cette date, pendant son délai de grâce et après. Vous pouvez ainsi vous abonner avant la date de fin sans jamais avoir d'interruption. Il n'est pas proposé tant qu'un abonnement renouvelle l'extension, ni pour une licence sans date de fin.
- Certaines offres sont vendues selon **deux formules** : mensuelle et annuelle, l'annuelle étant généralement remisée. Leur fenêtre de détails propose alors **Achat mensuel** et **Achat annuel** au lieu d'un seul bouton ; les deux mènent au même paiement.
- **Installer** (ou **Mettre à jour** lorsqu'une version plus récente est publiée) télécharge le paquet. Pour une extension payante, il vérifie d'abord votre licence — si l'extension n'est pas encore licenciée, une boîte de dialogue propose d'acheter ou de coller une licence, puis continue automatiquement. Le téléchargement passe par exactement la même vérification de signature et le même aperçu à blanc qu'un téléversement manuel. Les extensions avec démo affichent un lien **Voir en action**. Le bouton indique **Mettre à jour** uniquement pour une extension déjà installée ; sinon il s'agit d'un simple **Installer** qui récupère la version publiée.

Le catalogue est organisé en cinq sections — **Stratégie, planification & transformation**, **Gouvernance & automatisation**, **Intégrations**, **Réglementations** et **Services** — chacune avec son propre titre, pour voir d'un coup d'œil de quel type d'offre il s'agit ; tout ce que le catalogue n'a pas classé apparaît sous **Autres** à la fin. Dans les sections, les pastilles de tags (commercial, des thèmes comme intégration, et gratuit tant qu'un élément de la Boutique ou de votre instance nécessite une licence) servent de filtre : une barre de filtres apparaît au-dessus de la liste, cliquer sur des pastilles la restreint (plusieurs pastilles se combinent), les sections sans correspondance disparaissent et **Tous** réinitialise la vue.

Une **offre de service** — quelque chose qui ne s'installe pas, comme un abonnement de support — se vend et se licencie comme une extension, mais sans bundle. Sa tuile et sa fenêtre de détails ne proposent que **Acheter**, n'affichent aucune version et le disent clairement ; une fois l'achat confirmé, la même pastille de licence (*Se renouvelle le …*) apparaît sur la tuile, et votre e-mail de confirmation explique comment utiliser ce que vous avez acheté.

La Boutique ne liste ni n'installe jamais une extension auto-construite ou communautaire : une clé d'extension commençant par `local-` ou `community-` est refusée par la Boutique, de même qu'un paquet téléchargé dont la clé d'extension diffère de l'offre que vous avez installée. Les extensions auto-construites se téléversent dans l'onglet Installées, et les extensions communautaires s'installent depuis la section Communauté dans l’onglet indiqué dans le tableau ci-dessus.

L’onglet Boutique consulte le catalogue public sans compte. Si le catalogue activé est inaccessible, la page signale le problème de connexion et ne propose aucune mise à jour groupée. Si la Boutique est désactivée, l’onglet est masqué.

L'instance **vérifie également le catalogue une fois par jour** et signale les changements, afin qu'une nouvelle extension — ou un correctif de sécurité pour une extension déjà utilisée — n'attende pas que quelqu'un ouvre cette page par hasard. Les administrateurs (toute personne dont le rôle accorde `admin.manage_extensions`) reçoivent une notification dans la cloche lorsqu'une nouvelle extension est publiée dans la boutique, et une autre lorsqu'une extension installée dispose d'une version plus récente. Chaque changement est annoncé une seule fois, et un jour de sortie chargé arrive sous la forme d'une notification par catégorie plutôt qu'une par extension. Rien n'est téléchargé ni installé — la notification vous amène simplement ici. La vérification quotidienne peut être totalement désactivée dans [Admin → Paramètres → Notifications de mise à jour](settings.md#update-notifications).

L'onglet indique également quand la boutique a été lue pour la dernière fois, avec un bouton **Vérifier maintenant** qui lance la vérification immédiatement et rapporte ce qu'elle a trouvé : vous confirmez ainsi que la vérification quotidienne fonctionne sans attendre un jour. En cas d'échec, la raison s'affiche ici au lieu de rester silencieuse.

## Essais

Les essais ne concernent qu'une extension vendue. Une telle extension peut proposer un **essai gratuit de 30 jours** — repérez le bouton **Démarrer l'essai de 30 jours** dans l'onglet Boutique (ou l'option d'essai sur le site de la boutique). Démarrer un essai fonctionne comme un achat sans paiement : aucune fiche bancaire n'est requise, votre licence se met à jour automatiquement (une copie arrive aussi par e-mail pour les installations isolées), et l'extension fonctionne avec toutes ses fonctionnalités pendant 30 jours.

- Chaque instance Turbo EA peut essayer une extension donnée **une seule fois**.
- Un essai se termine exactement à sa date de fin — il n'y a pas de période de grâce. L'extension cesse alors de fonctionner jusqu'à ce que vous vous abonniez ; **vos données ne sont jamais supprimées**, et tout revient dès qu'une licence d'abonnement est appliquée.
- L'onglet « Installées » affiche les droits d'essai sous la forme **Essai jusqu'au …**.
- Les essais se terminent d'eux-mêmes — il n'y a rien à annuler et rien n'est jamais facturé.

## Installer une extension { #installing-an-extension }

1. Pour une extension payante, appliquez d'abord votre licence si ce n'est pas déjà fait (voir ci-dessous). Une extension gratuite ou auto-construite n'en nécessite aucune.
2. Ouvrez **Admin → Extensions**, cliquez sur **Installer depuis un fichier…** au-dessus du catalogue dans l'onglet Boutique ou au-dessus de la liste dans l'onglet Installées (et dans le message affiché lorsque la boutique est injoignable) et téléversez le fichier `.teax` reçu ou construit.
3. Turbo EA vérifie la signature et ouvre une **boîte de dialogue d'installation** avec un **aperçu** : pour les extensions de contenu, il s'agit d'une simulation de chaque type de fiche, groupe d'étiquettes, fiche et relation que l'extension créerait ou mettrait à jour — rien n'est encore écrit.
4. Vérifiez l'aperçu — il défile à l'intérieur de la boîte de dialogue — puis cliquez sur **Installer l'extension** en bas de celle-ci : le bouton y reste, quelle que soit la longueur de l'aperçu.
5. Si l'extension contient du code backend, un bandeau demande de redémarrer le conteneur backend (`docker compose restart backend`). Les extensions de contenu et d'interface sont actives immédiatement — les utilisateurs voient la nouvelle interface au prochain chargement de page.

Téléverser deux fois le même paquet est sans risque — l'aperçu montre tout comme « ignoré » et l'application ne change rien.

## Mettre à jour une extension

Lorsque la boutique publie une version plus récente d'une extension installée, l'onglet Installées affiche une puce **Mettre à jour vers X** à côté de la version (et le bouton de l'onglet Boutique devient **Mettre à jour**). Dans l'onglet Boutique, la vignette de l'extension indique les deux informations dans une seule puce — la version que vous avez et la disponibilité d'une mise à jour, par exemple **Installée 1.0.0 · mise à jour disponible** — afin qu'une extension installée ne passe jamais pour une extension qu'il vous reste à installer. Un clic sur **Mettre à jour vers X** ou **Mettre à jour** vérifie la signature et télécharge le bundle, puis vous montre **ce que contient la version** — les notes de version de l'extension, avec un lien **Journal des modifications complet** vers le reste — avec **Installer** et **Annuler**. Rien n'est écrit avant que vous n'appuyiez sur **Installer** ; **Annuler** supprime le téléchargement. Une première installation n'a aucune version antérieure à comparer et s'applique toujours en un clic. Pendant une installation ou une mise à jour, le bouton (ou la puce) affiche un indicateur d'activité et reste désactivé jusqu'à la fin ; la boîte de dialogue d'installation affiche l'opération quel que soit l'endroit d'où vous l'avez lancée. Deux garde-fous s'appliquent :

- Mettre à jour une extension que vous avez délibérément **désactivée** la laisse désactivée — la nouvelle version est installée sur le disque, mais son contenu reste masqué et rien ne s'exécute tant que vous ne la réactivez pas.
- Installer un paquet **plus ancien** que la version installée demande d'abord une confirmation explicite : une rétrogradation peut ne pas comprendre les données écrites par la version plus récente. Rien n'est supprimé dans les deux cas.

**Tout mettre à jour (N)** apparaît si la Boutique est accessible et si au moins une extension installée de la Boutique dispose d’une mise à jour admissible. Examinez les versions et les notes de version. La file inclut les paquets gratuits et ceux dont la licence est active ou en période de grâce. Les mises à jour nécessitant une licence figurent à part. Les services, nouvelles installations, paquets communautaires et paquets internes réservés sont exclus.

![Examen des mises à jour admissibles](../assets/img/fr/93b_tout_mettre_a_jour.png)

Confirmez la sélection pour mettre à jour un paquet à la fois. Chaque mise à jour passe par les contrôles habituels de signature et d’aperçu. Les retours à une version antérieure et les mises à jour pour lesquelles la licence requise est manquante sont ignorés. Une ligne en erreur dans l’aperçu fait échouer la mise à jour. La file continue après un échec confirmé. Si vous cliquez sur **Arrêter** ou quittez la page, l’opération en cours se termine et la suivante ne démarre pas.

Si le résultat d’une installation est incertain, la file s’arrête. Les mises à jour et les installations manuelles restent bloquées jusqu’à confirmation du résultat par le serveur. Si vous fermez le récapitulatif, quittez la page ou la rechargez dans le même onglet du navigateur, la page reprend la vérification de l’identifiant d’installation sans soumettre à nouveau la mise à jour. Vérifiez les échecs, les éléments ignorés et les redémarrages nécessaires avant de recommencer.

Une fois la mise à jour appliquée, toutes les personnes qui peuvent utiliser l'extension reçoivent une notification **Extension mise à jour** dans la cloche et peuvent y ouvrir les mêmes notes de version. Un paquet de données communautaire fait exception : sa mise à jour n'envoie aucune notification, et seuls les administrateurs peuvent lire ses notes de version. Elle est activée par défaut et n'est jamais envoyée par e-mail ; chacun peut la désactiver dans ses préférences de notification.

## Licences et renouvellement

Cette section s'applique à une extension payante ou à une licence qui vous est délivrée directement. Les extensions gratuites et auto-construites n'en ont pas besoin.

Lorsque rien sur votre instance ne requiert de licence (aucune n'est installée, toutes les extensions installées sont gratuites et la Boutique ne vend rien), l'onglet Installées n'affiche aucun avis de licence, seulement un simple bouton **Saisir la licence…**. Lorsque quelque chose en requiert une et qu'aucune licence n'est encore installée, l'onglet affiche l'avis *Aucune licence installée* avec le même bouton. Les indications d'achat de l'onglet Boutique et de l'ID d'instance suivent la même règle.

Appliquez une licence via **Saisir la licence…** dans l'onglet Installées (collez le texte ou téléversez le fichier) — le bouton apparaît aussi sur chaque ligne d'extension qui en a besoin. La page affiche ensuite le titulaire et une pastille par droit avec sa date d'expiration.

Votre instance ne détient **qu'une licence à la fois** — en appliquer une nouvelle remplace la précédente. Les licences émises par le Store contiennent toujours tous les achats effectués pour votre instance : le remplacement est donc sans risque. Si vous détenez aussi des licences émises manuellement, demandez à votre fournisseur une licence combinée plutôt que d'appliquer des fichiers par extension ; si une licence appliquée devait retirer des droits encore couverts par la licence actuelle, Turbo EA les liste et demande d'abord confirmation (aucune donnée n'est supprimée dans tous les cas).

Quand un droit dépasse son échéance, il entre dans un **délai de grâce** (30 jours par défaut) : tout continue de fonctionner et les administrateurs voient un bandeau d'avertissement. Passé ce délai, l'extension est **désactivée en douceur** — ses pages disparaissent, son API refuse les requêtes, ses tâches d'arrière-plan se mettent en pause. **Aucune donnée n'est jamais supprimée.** L'application d'un fichier de licence renouvelé restaure tout instantanément, sans redémarrage.

Les licences achetées via la Boutique se renouvellent d'elles-mêmes sur les instances connectées : après chaque paiement réussi, votre instance récupère automatiquement la licence prolongée — rien à coller. Sur une instance isolée, le renouvellement se résume à coller le fichier de licence mis à jour reçu par e-mail (ou à le demander à votre éditeur) — rien de plus.

### Passer d'une licence délivrée directement à un abonnement

Une licence qui vous est délivrée directement — pour une évaluation, par exemple — a une date de fin et ne se renouvelle pas. Pour que l'extension continue de fonctionner, abonnez-vous depuis l'onglet **Boutique** (**Acheter** sur la vignette de l'extension ou dans sa fenêtre de détails) à tout moment avant ou après cette date. **Renouveler** dans l'onglet Installées mène au même endroit : lorsque la boutique n'a pas de licence plus récente pour vous, la boîte de dialogue qui s'ouvre propose **Acheter** pour cette extension à côté du champ de collage d'une licence.

La licence fournie par votre achat remplace celle que vous détenez. Si celle-ci couvre aussi d'autres extensions que la licence achetée n'inclut pas, Turbo EA s'arrête avant de l'appliquer, énumère ces extensions et demande confirmation — la même confirmation que pour une licence collée. Si vous annulez, rien ne change et votre achat n'est pas perdu : sa licence figure dans votre e-mail de confirmation, à coller quand vous le souhaitez. Pour tout conserver sous une seule licence, demandez d'abord à votre fournisseur d'ajouter les autres droits à votre licence de la boutique.

### Statut de renouvellement automatique et résiliation

Chaque pastille d'entitlement indique ce qui se passe à sa date : **Se renouvelle le {date}** pour un abonnement actif, ou **Expire le {date} — ne sera pas renouvelé** après une résiliation. L'information provient de la licence signée elle-même : elle est donc exacte aussi sur les instances isolées — le fichier de licence envoyé par e-mail après tout changement d'abonnement porte le statut à jour ; collez-le et la pastille est actuelle.

Pour voir la date de renouvellement, résilier ou rétablir le renouvellement automatique, changer le moyen de paiement ou télécharger les factures, utilisez **Gérer l'abonnement** à côté du nom du licencié (affiché pour les licences achetées via la Boutique). Le bouton ouvre votre portail de facturation dans un nouvel onglet — aucun compte requis. Sur une instance isolée, le bouton ne peut pas joindre la boutique ; utilisez plutôt le lien **Gérer l'abonnement** présent dans chaque e-mail de licence (seul votre navigateur a besoin d'Internet, pas votre instance Turbo EA).

Résilier ne coupe jamais rien immédiatement : l'extension continue de fonctionner jusqu'à la fin de la période payée, puis le déroulé normal grâce + désactivation douce s'applique. **Vos données ne sont jamais supprimées**, et un réabonnement restaure tout.

## Activer, désactiver et désinstaller

- L'interrupteur **Activée** désactive une extension immédiatement en douceur (sans redémarrage) et peut être rebasculé à tout moment. Pour les packs de contenu, cela masque leurs types de fiches du métamodèle — les fiches restent en place.
- **Désinstaller** supprime les fichiers de l'extension et masque ses types de fiches du métamodèle. Les fiches et les tables propres à l'extension sont délibérément conservées, et tout — types compris — réapparaît en cas de réinstallation.

## Permissions

La page Extensions, la liste des publicateurs et les installations exigent `admin.manage_extensions`. Les opérations d’API d’octroi et de retrait de la confiance exigent indépendamment `admin.trust_extension_publishers`. Cette permission seule ne permet aucune installation. Les extensions peuvent définir leurs propres clés de permission (`ext.<name>.…`) sous **Admin → Utilisateurs & Rôles**.

## Fonctionnalités de champ avancées

Certaines extensions débloquent des **types de champ personnalisés** — de nouveaux types au-delà de l'ensemble intégré (par exemple une note configurable de 1 à 5 ou de 0 à 10). Ils n'apparaissent dans l'éditeur de champ du métamodèle **que tant que l'extension qui les fournit est installée et sous licence**. Si une telle extension est ensuite désactivée ou que sa licence expire, les valeurs déjà saisies continuent de s'afficher en texte simple, en lecture seule — rien n'est effacé ni supprimé — et les types personnalisés disparaissent simplement de l'éditeur de champ jusqu'à ce que l'extension soit de nouveau active.

### Champs qu'une extension ajoute à vos types de fiches

Une extension peut ajouter une section de champs à un type de fiche existant (par exemple un bloc d'attributs réglementaires sur les Applications). Ces champs ne peuvent être **modifiés que tant que l'extension est activée et sous licence** (abonnement actif, son délai de grâce, ou extension gratuite). Lorsque l'extension est désactivée ou que sa licence expire :

- les valeurs restent sur chaque fiche et demeurent visibles — rien n'est vidé ni supprimé ;
- les champs passent en **lecture seule** partout : sur la fiche (signalés par un cadenas et une pastille **lecture seule**), dans l'édition en grille et l'édition en masse de l'inventaire, dans les imports de tableur, via l'API REST, le serveur MCP et les autres extensions. Toute modification de l'un d'eux est refusée avec l'erreur `extension_fields_locked` ; enregistrer une fiche sans les toucher conserve leurs valeurs ;
- les imports depuis ServiceNow ou une autre plateforme, ainsi que l'annulation d'un lot dans le journal d'audit, laissent un tel champ à sa valeur actuelle et signalent qu'il a été ignoré, tandis que le reste de l'enregistrement est appliqué.

Appliquer une licence renouvelée ou réactiver l'extension rend aussitôt les champs modifiables, sans redémarrage. Dans l'éditeur du métamodèle, ces champs restent rattachés à leur extension : retirer ou ajouter ce rattachement n'est pas possible. Tant que l'extension est installée et activée, enregistrer le type de fiche dans l'éditeur du métamodèle ou importer un paquet d'espace de travail ne supprime jamais la section, les champs ni les sous-types qu'elle a ajoutés : l'éditeur ne propose aucune suppression pour eux (une section à vous qui contient l'un de ses champs peut être supprimée une fois ce champ déplacé ailleurs), et le seul moyen de les retirer est de désactiver ou de désinstaller l'extension. Vous pouvez toujours renommer la section, déplacer ses champs dans vos propres sections et modifier le libellé d'un champ : l'enregistrement du type de fiche et un redémarrage conservent ces modifications. Les champs déplacés restent là où vous les avez mis, mais la mise à jour de l'extension ou sa réactivation rétablit le nom de section et les libellés de champ définis par l'extension. Si un tel champ a été perdu d'une autre manière, il est restauré automatiquement au prochain démarrage. Ce qu'une extension désactivée ou désinstallée a laissé derrière elle (par exemple une section conservée parce qu'elle contient un champ qui vous appartient) peut être supprimé comme n'importe quelle autre section.

### Dates de cycle de vie définies par une extension {: #lifecycle-dates-set-by-an-extension }

Une extension peut tenir à jour d'elle-même certaines phases du cycle de vie de certaines fiches — par exemple une règle qui déduit les dates **Actif** et **Fin de vie** d'une application à partir des dates de ses relations. Tant qu'elle le fait, ces dates sont définies **automatiquement** : la section Cycle de vie de la fiche les signale par une pastille **Automatique** qui nomme l'extension, et personne ne peut les modifier à la main — ni dans la fiche, ni par un import de tableur (qui les ignore et indique combien), ni par l'API REST ou le serveur MCP (qui refusent tous deux avec l'erreur `lifecycle_maintained`). Les autres phases de la fiche restent modifiables, maintenues dans l'ordre chronologique avec les phases automatiques. Pour cela, une extension a besoin du droit `core.cards.maintain_lifecycle` (voir ci-dessous).

Le verrou ne tient **que tant que l'extension est activée et sous licence**. La désactiver, la désinstaller ou laisser sa licence expirer rend toutes les dates modifiables aussitôt — sans redémarrage — et **ne supprime jamais une valeur** : les dates que l'extension a définies restent sur la fiche jusqu'à ce que quelqu'un les modifie. Pour le reste, les dates automatiques sont des dates de cycle de vie ordinaires : elles apparaissent dans l'**Historique** de la fiche sous l'extension, peuvent rompre l'approbation d'une fiche approuvée comme toute autre modification, et les rapports qui lisent le cycle de vie — le [rapport Coûts](../guide/reports.md#cost-report), le [rapport Cycle de vie](../guide/reports.md#lifecycle-report) et les rapports avec [voyage dans le temps](../guide/reports.md#time-travel) — les suivent.

Le **texte d'aide de champ** — une aide repliable affichée sous un champ pendant la saisie — ne demande aucune extension : depuis la version 2.174.0, tout administrateur du métamodèle le rédige dans l'éditeur de champ (voir [Métamodèle](metamodel.md)). Une extension peut toujours fournir un texte d'aide avec les champs qu'elle apporte ; cette aide s'affiche en lecture seule dans l'éditeur de champ.

## Autorisations d'accès aux données {: #data-access-grants }

La plupart des extensions ne travaillent qu'avec leurs propres données. Une extension qui s'intègre aux données du cœur — par exemple un connecteur qui synchronise les todos avec un outil de suivi externe comme Jira ou MS Planner ([#921](https://github.com/vincentmakes/turbo-ea/discussions/921)) — doit déclarer des **grants** dans son manifeste signé :

- `core.todos.read` / `core.todos.write` — lire ou modifier les todos via le SDK d'extension. L'écriture inclut la lecture. Sur les todos système (comme les demandes de signature), une extension de synchronisation ne peut définir que la référence externe affichée en pastille — elle ne peut jamais les terminer, les modifier, les réassigner ni les supprimer, et les todos appartenant à une autre extension restent hors de portée.
- `core.events.todo` — recevoir les événements de changement des todos, afin qu'un connecteur réagisse immédiatement au lieu d'attendre son prochain cycle d'interrogation.
- `core.users.read` — consulter les utilisateurs (nom, e-mail et statut actif uniquement) afin qu'un connecteur puisse faire correspondre les responsables avec les comptes de l'outil externe. Aucune donnée de rôle, de connexion ou de préférence n'est exposée, et les extensions ne peuvent jamais modifier les utilisateurs.
- `core.cards.read` — lire les fiches, les relations et le métamodèle, par exemple pour qu'un connecteur puisse faire correspondre vos applications avec les enregistrements d'un système externe. Les fiches archivées restent hors de vue.
- `core.cards.write` — créer, modifier ou archiver des fiches et ajouter des relations, avec exactement la validation qu'applique l'éditeur de l'application. Les mises à jour fusionnent les valeurs de champs au lieu de les remplacer, si bien qu'une extension ne peut jamais effacer des données qu'elle ne gère pas, et il n'existe **aucune suppression définitive** — l'archivage, avec sa fenêtre de restauration, est la seule suppression possible pour une extension.
- `core.events.card` — recevoir les événements de modification des fiches et des relations, afin qu'un connecteur réagisse immédiatement aux changements de l'inventaire au lieu d'attendre son prochain cycle d'interrogation.
- `core.notifications.channel` — remettre les notifications que vous avez choisies sur un canal propre à l'extension, par exemple un message de chat. L'extension reçoit le titre, le message et le lien d'une notification ainsi que votre identifiant d'utilisateur ; elle ne reçoit pas votre adresse e-mail à moins de déclarer aussi `core.users.read`, et elle ne reçoit jamais un type que vous n'avez pas activé pour elle. Les notifications qui restent uniquement dans la cloche ne sont jamais envoyées à un canal d'extension. Chaque canal d'extension est au départ **désactivé** pour tous les types de notification — y compris les avis administratifs (nouvelle extension, mise à jour d'extension, mise à jour de Turbo EA) : ouvrez vos préférences de notification depuis la cloche et activez la colonne du canal pour les types souhaités. Un avis déjà affiché dans la cloche avant l'activation du canal n'est pas renvoyé.
- `core.adr.read` — lire les décisions d'architecture (référence, titre, statut, fiches liées et les données propres de l'extension sur celles-ci).
- `core.adr.write` — déposer une décision d'architecture en **brouillon** et la lier à des fiches actives, par exemple une extension qui consigne le résultat d'une analyse comme décision à examiner. L'écriture inclut la lecture. Une extension ne peut jamais signer une décision, l'envoyer en revue ni changer son statut — cela reste à vos utilisateurs — et ne peut stocker sur l'enregistrement que des données sous ses propres clés `ext.<key>.*`. Chaque dépôt est consigné dans Admin → Journal d'audit comme un lot `ext:<key>`.
- `core.risks.read` — lire le registre des risques (référence, titre, catégorie, niveau, statut, responsable, fiches liées).
- `core.risks.write` — déclarer un risque et le lier à des fiches, par exemple une règle qui enregistre un risque lorsqu'une application sans responsable dépasse un seuil de coût. L'écriture inclut la lecture. Un risque déclaré ainsi affiche **Extension** comme source dans le registre, reçoit sa référence de la même séquence que les autres, et son responsable reçoit le todo et la notification habituels. Une extension peut ensuite modifier le titre, la description, le responsable et la date cible des risques qu'**elle** a déclarés — jamais ceux des autres, et jamais le statut d'un risque : le faire avancer, l'accepter et le clore restent à vos utilisateurs.
- `core.notifications.send` — envoyer une notification à des personnes nommées, par exemple « une règle que vous avez configurée vient de se déclencher ». Elle arrive sous le type **Avis d'extension**, ou sous un type que l'extension déclare elle-même et qui obtient alors sa propre ligne dans les préférences de notification de chacun (in-app activé, e-mail désactivé par défaut) — dans les deux cas, chaque personne décide si elle atteint sa cloche, sa boîte mail ou un canal d'extension, et peut la désactiver. Certaines de ces notifications ouvrent leur détail dans l'application au clic, en ne proposant la fiche concernée et la page propre de l'extension qu'aux personnes autorisées à les ouvrir. Le lien d'une telle notification ne peut pointer qu'à l'intérieur de Turbo EA.
- `core.cards.maintain_lifecycle` — définir automatiquement certaines phases du cycle de vie des fiches et les verrouiller contre les modifications manuelles tant que l'extension est active (voir [Dates de cycle de vie définies par une extension](#lifecycle-dates-set-by-an-extension)). La désactivation de l'extension ou une licence expirée lève le verrou et conserve les valeurs.
- `core.stakeholders.write` — attribuer ou retirer des rôles de partie prenante sur des fiches, avec exactement les rôles que définit le type de fiche. C'est un grant distinct de `core.cards.write`, car un rôle de partie prenante confère à la personne des permissions sur la fiche.
- `core.surveys.read` — lire le nom, le statut et le taux de réponse d'une enquête.
- `core.surveys.write` — envoyer une enquête de maintenance des données aux parties prenantes d'un ensemble de fiches, par exemple une règle planifiée qui demande aux responsables de chaque application critique sous l'objectif de qualité des données de compléter leur fiche — une demande par personne au lieu d'un todo par fiche. L'écriture inclut la lecture. L'enquête apparaît dans **Admin → Enquêtes** sans auteur, ses champs sont exactement ceux que définit le type de fiche, et chaque personne reçoit la notification d'enquête habituelle. Une extension ne peut jamais clore une enquête ni appliquer ses réponses — cela reste à vous — et annuler l'exécution qui l'a envoyée (Admin → Journal d'audit) clôt l'enquête et retire les demandes auxquelles personne n'avait encore répondu.
- `core.agent.tools` — proposer certaines des opérations propres à l'extension aux assistants IA via le [serveur MCP](mcp.md#extension-operations), comme lister ou créer les enregistrements de l'extension. Un assistant ne les voit que tant que l'extension est installée, activée et sous licence, et seulement celles que les permissions de son utilisateur autorisent ; il les appelle avec la propre connexion de cet utilisateur, de sorte que les contrôles de permission de l'extension s'appliquent comme dans l'application web. La configuration de l'extension — paramètres, identifiants, tests de connexion, données de démonstration — n'est jamais proposée, pas plus que les téléchargements de fichiers.

Les grants font partie du bundle signé : ils sont figés à l'empaquetage et visibles avant l'installation. Ils ne s'appliquent que tant que l'extension est installée, activée et sous licence — la désactiver ou laisser la licence expirer révoque l'accès immédiatement, sans redémarrage. Chaque modification effectuée par une extension est consignée dans **Admin → Journal d'audit** sous l'origine **Extension**, et un todo miroité depuis un outil externe affiche une puce pointant vers l'élément externe.

Chaque modification faite par une extension apparaît dans **Admin → Journal d'audit** sous forme de lot `ext:<clé>` avec les différences champ par champ, et peut y être annulée comme n'importe quel autre lot. Les opérateurs gardent le dernier mot : la variable d'environnement `EXTENSION_WRITES_ENABLED=false` suspend instantanément toutes les écritures des extensions (les lectures continuent, sans redémarrage), et `EXTENSION_MAX_WRITES_PER_BATCH` / `EXTENSION_MAX_BATCHES_PER_MINUTE` plafonnent ce qu'une extension peut modifier par lot et par minute.

## Où apparaissent les pages d'extension

Les pages d'extension apparaissent dans la navigation une fois l'extension installée et sous licence — généralement comme leur propre entrée de menu de premier niveau, bien que certaines soient placées dans un menu du cœur aux côtés des entrées intégrées : les rapports sous **Rapports**, et les pages de gouvernance, de risque ou de conformité sous **Gouvernance**. Une page regroupée revient à une entrée de premier niveau lorsque son menu n'est pas disponible — le module est désactivé, ou vous n'avez pas la permission correspondante — elle ne disparaît donc jamais de la navigation. Les contributions Métier ou Applications apparaissent dans le sous-menu **Architecture** correspondant. Les identifiants de groupes d’extension et les indications de placement existants restent compatibles lorsque leur cible passe dans un sous-menu.
