# Transfert de workspace

Le transfert de workspace (**Administration → Paramètres → Migration → Transfert de workspace**) déplace du contenu entre instances Turbo EA. Utilisez-le pour promouvoir un workspace de Test vers Production en conservant les connexions et les paramètres d’accès aux rapports et aux vues propres à chaque environnement.

![Transfert de workspace](../assets/img/fr/58_transfert_espace_travail.png)

## Données transférées et données locales {#what-moves-and-what-stays-local}

| Domaine | Transféré dans le ZIP | Conservé dans chaque environnement |
|---|---|---|
| Données de l’espace de travail | Types de fiches, fiches, relations, coûts, licences, diagrammes, tableaux de bord, données des modules pris en charge et pièces jointes | Favoris de fiches et de diagrammes, journal d’audit et historique des KPI |
| Rapports enregistrés et vues de l’inventaire | Contenu et référence au propriétaire des éléments publics ou partagés. Les nouvelles copies sont privées, avec OData désactivé. | Éléments privés, visibilité, destinataires, droits de modification, choix de vue par défaut et publication OData |
| Utilisateurs | E-mail, nom affiché et rôle pour relier propriété et affectations | Mots de passe et identités SSO |
| Préférences de l’espace de travail | Devise, calendrier fiscal, format de date, identité visuelle, langues activées, types de suggestions IA et paramètre d’analyse du portefeuille | SSO et correspondances de rôles, messagerie, fournisseur IA, MCP, inscription autonome, connexions et correspondances ServiceNow |
| Opérations locales | — | Identifiants, secrets des extensions, marqueurs des tâches planifiées et avis de mise à jour et d’extension |

Les exports Admin et Ops appliquent la même politique. Si un rapport ou une vue existe déjà sur la destination, son accès local est conservé. Les anciens ZIP suivent les mêmes exclusions à l’import. Pour une restauration complète, suivez la [procédure de sauvegarde](operations.md#sauvegardes).

[Diagramme du transfert de workspace](../superpowers/specs/2026-12-11-workspace-transfer-local-data-design.md#what-travels)

## Ce qui est inclus

Le bundle ZIP contient un classeur Excel avec une feuille par domaine et un dossier `assets/` pour les fichiers tels que les pièces jointes et les diagrammes :

- **Métamodèle** — types de fiches et types de relations, y compris tous les champs personnalisés, sous-types, sections et traductions.
- **Configuration** — rôles, rôles de parties prenantes par type, groupes de tags et tags, champs calculés, principes EA et réglementations de conformité.
- **Paramètres du workspace** — devise, format de date, identité visuelle de connexion, langues activées, types de fiches proposant des suggestions IA et activation des analyses du portefeuille.
- **Utilisateurs** — e-mail, nom affiché, rôle et indicateur d'activité (utilisés pour re-lier la propriété et les affectations sur la cible). Aucun mot de passe ni identité SSO.
- **Postes de coûts** — le catalogue des postes de coûts (clés, libellés, traductions, indicateur d'archivage) et les postes de coûts de chaque Application ou Composant IT par exercice.
- **Indicateurs et types de licence** — les feuilles `LicenseMetrics` et `LicenseTypes` (les types de chaque indicateur), et les quantités de licences de chaque Application ou Composant IT par exercice dans `CardLicenses`. Un lot écrit avant l'existence des indicateurs de licence est converti à l'import : les indicateurs et l'indicateur de chaque type sont déduits des données des fiches du lot, et l'ancien champ *Modèle de licence* est abandonné. Un lot contenant les nouvelles feuilles, importé dans une instance plus ancienne, n'est pas refusé, mais l'instance plus ancienne les ignore.
- **Inventaire** — chaque fiche (avec sa hiérarchie, son cycle de vie et ses attributs), les tags de fiches et les relations.
- **Contexte de fiche** — parties prenantes, liens vers documents, commentaires, tâches et pièces jointes.
- **Données des modules** — BPM (diagrammes de processus, éléments, versions de flux et évaluations), PML (rapports d’état, budgets prévus, postes de coûts, factures, risques, tâches, WBS et dépendances), registre des risques GRC (risques, tâches et occurrences d’atténuation et liens vers les fiches), constats de conformité GRC (et analyses associées), décisions architecturales (liens vers les diagrammes libres), Statements of Architecture Work (avec leurs images), diagrammes libres, portails web et enquêtes.
- **Règles d'automatisation** — les [règles](automations.md) de **Admin > Automatisations**, les fiches, personnes, rôles et tags qu'elles désignent étant pointés vers leurs copies sur la destination. Chaque règle arrive **en pause**, quel qu'ait été son état à la source. Une règle déjà présente sur la destination est laissée telle quelle. Une règle qui nomme un élément absent de la destination, ou qui appelle un hôte que la destination n'autorise pas, figure dans la liste des points à corriger et ne peut pas être activée tant que vous ne l'avez pas corrigée. L'adresse complète d'un webhook voyage dans le fichier : traitez le bundle en conséquence.
- **Rapports et vues de l’inventaire publics ou partagés** — le bundle contient leur contenu et la référence au propriétaire. Les nouvelles copies sont privées. Les copies existantes conservent leurs paramètres d’accès sur la destination.
- **Assets** — les pièces jointes binaires, les images du texte des décisions et des SoAW, le XML des diagrammes et BPMN, ainsi que le logo/favicon voyagent sous forme de fichiers séparés dans le dossier `assets/` du bundle.

La section **Diagrammes** inclut aussi le dessin enregistré des **Relations entre objets métier**. L’import conserve la position des nœuds lorsque les fiches et les relations reçoivent de nouveaux identifiants sur la cible. Les brouillons restent dans le navigateur où ils ont été modifiés. Les suppressions de l’inventaire en attente restent dans la session de modification d’origine.

La feuille **StakeholderRoles** transporte le réglage **Obligatoire** dans `is_required`. Un ancien paquet sans cette colonne conserve le réglage du rôle correspondant à destination. Un nouveau rôle importé reste facultatif. L'import peut laisser des rôles obligatoires vides; le détail de qualité les indique.

## Ce qui n'est jamais inclus

Les types de fiche transportent leurs exigences d’approbation. Les correspondances Draw.io 4.0 incluent les remplacements de sous-type, le sens de la relation et le mode Access. Les viewpoints Studio 3.2, Enterprise Objects et formes préférées restent sur la destination. Un sous-type local associé mais omis est conservé. L’historique des révisions Draw.io et les reçus de soumission natifs restent locaux.

Chaque instance conserve les données suivantes, y compris lors de l’import d’une ancienne archive.

- **Choix personnels** — fiches et diagrammes favoris, rapports privés et vues privées de l’inventaire.
- **Accès aux rapports et aux vues** — visibilité, destinataires, droits de modification, choix de vue par défaut et publication OData restent sur chaque instance. OData est désactivé pour les nouvelles vues.
- **Accès et connexions** — SSO, rôles d’annuaire, inscription autonome, MCP, fournisseur IA, paramètres de messagerie et URL publique, connexions et correspondances ServiceNow.
- **État des automatisations** — les paramètres des automatisations, les hôtes de webhook autorisés, les secrets de signature, le journal d'activité et les fiches que chaque règle a déjà traitées.
- **Identifiants et état opérationnel** — mots de passe, clés API, secrets des extensions, marqueurs des tâches planifiées et avis de mise à jour et d’extension.


- **Les résultats d'analyse TurboLens** (analyse des fournisseurs, clusters de doublons, évaluations de modernisation, évaluations d'architecture enregistrées) et l'historique des KPI du tableau de bord sont locaux à l'instance — relancez les analyses sur la cible. Les constats de conformité font exception et sont bien transférés.
- **État local du navigateur** — il ne voyage pas : l’ordre ponctuel des colonnes de la grille de l’inventaire se trouve dans le navigateur, non dans la base de données. La disposition enregistrée dans une vue publique ou partagée accompagne cette vue.

## Exporter

1. Ouvrez **Administration → Paramètres → Migration → Transfert de workspace**.
2. (Optionnel) cochez **Inclure les fiches archivées** pour ajouter l'inventaire archivé au bundle.
3. Cliquez sur **Exporter le bundle**. Votre navigateur télécharge `workspace_export_<timestamp>.zip`.

## Importer

1. Sur l'instance **cible**, ouvrez **Administration → Paramètres → Migration → Transfert de workspace**.
2. Sous **Importer un workspace**, cliquez sur **Choisir un bundle…** et sélectionnez le `.zip` que vous avez exporté.
3. Turbo EA analyse le bundle et affiche un **aperçu à blanc** (dry-run) — un tableau par section indiquant combien d'entités seraient créées, mises à jour, ignorées ou sont en conflit. Rien n'est encore écrit.
4. Examinez l'aperçu, puis cliquez sur **Appliquer l'import**.

Si le serveur redémarre pendant un import, laissez la page ouverte le temps qu’elle se reconnecte et vérifie l’état du transfert. Si une interruption est signalée, vérifiez l’espace de travail cible, cliquez sur **Annuler**, puis importez à nouveau le fichier pour obtenir un nouvel aperçu.

L'import est **idempotent** : le métamodèle et la configuration sont appariés par clé, les fiches par identifiant externe ou par type + chemin hiérarchique, et les utilisateurs par e-mail. Réimporter le même bundle est sans risque — les entités déjà présentes sont ignorées plutôt que dupliquées. Les types de métamodèle built-in existants conservent leur identité ; seul leur schéma modifiable est fusionné. C'est aussi vrai pour les fiches archivées incluses dans le bundle : elles sont reconnues au lieu d'être créées à nouveau.

Le premier import d’un dessin enregistré des **Relations entre objets métier** l’ajoute à la cible si celle-ci ne possède encore aucun dessin de ce type. Si la cible possède déjà un dessin enregistré, même vide, l’import conserve ce dessin et ses positions. Consultez le détail **Références** pour voir les objets métier ou les liens que l’import n’a pas pu associer. Si la cible a déjà une autre application de référence pour un objet métier, le conflit figure dans les résultats de la section **Relations** et le nouveau lien conserve ses réglages CRUD.

### Lire l'aperçu

- **Lignes ignorées.** Une ligne peut être ignorée parce que les mêmes données existent déjà ou parce qu’elles restent locales. Dépliez une section pour voir les motifs et les éventuels messages de conflit ou d’échec.
- **Avis de version.** L'aperçu indique depuis quelle version de Turbo EA le bundle a été exporté et avertit lorsqu'elle diffère de l'instance qui importe. L'avertissement est purement indicatif — l'import s'exécute quand même — mais exporter et importer sur la même version reste la voie la plus sûre.
- **Les références suivent les fiches.** Les fiches, relations et étiquettes reçoivent de nouveaux identifiants internes sur la cible. Tout ce qui y fait référence — les fiches et relations dessinées sur un diagramme, les fiches liées et processus appelés d'un flux de processus, le périmètre et les filtres d'un rapport enregistré, les cibles et réponses d'une enquête, le filtre d'étiquettes d'un portail ou d'une vue enregistrée, le lien d'une tâche — est converti vers les identifiants de la cible. Dépliez une section pour voir le détail **Références**. Une entrée comptée comme *absente du paquet* désigne une fiche archivée ou supprimée à la source et reste inchangée ; cochez **Inclure les fiches archivées** à l'export pour emporter les fiches archivées et tout ce qui leur est lié.
- Le paquet PML contient le budget, les postes de coût, le facturé réel, leurs liens, les champs configurés et les dates associées. L'aperçu signale les lignes sans parent résolu et les correspondances incompatibles. Les anciens postes sans budget restent assignables. Une nouvelle importation ignore les lignes identiques et signale les différences. La précision des montants et la forme des références sont conservées.
- **Bundles d'une version antérieure.** Un bundle exporté avant Turbo EA 2.158.13 ne contient pas d'identifiants internes. Ses diagrammes sont reliés à nouveau par type de fiche et nom, en s'appuyant sur les fiches liées à chaque diagramme pour distinguer deux fiches de même nom ; une forme qui correspond encore à plusieurs fiches reste inchangée et est citée dans les messages. Les autres références d'un tel bundle ne peuvent pas être converties : réexportez si possible depuis une source en 2.158.13 ou plus récente.
- **Réparer un import précédent.** Si vous avez importé un bundle avec une version antérieure et que ses diagrammes affichent désormais leurs fiches comme supprimées, importez à nouveau le même bundle. Les lignes encore exactement telles que le premier import les a laissées sont réparées et comptées comme *Lignes d'un import précédent réparées* ; tout ce qui a été modifié depuis reste intact.

## Après l'import

- Sur une nouvelle instance, configurez le SSO, la messagerie et l’IA, puis choisissez si MCP et l’inscription sont activés.
- Les comptes existants conservent leurs rôles. Les nouveaux utilisent le rôle actif demandé ou, à défaut, Viewer. Sans rôle de repli actif, le compte concerné est ignoré et signalé. L’import conserve les états système et archivé de Viewer sur la destination.
- Les utilisateurs que la cible ne possède pas encore sont créés **désactivés**, car les mots de passe ne sont jamais transférés. L'aperçu et le résultat de l'import indiquent leur nombre ; activez-les sous **Administration → Utilisateurs** selon vos besoins.
- **La propriété suit l’adresse e-mail de l’utilisateur.** Vérifiez le compte correspondant pour les tâches affectées et les nouvelles copies privées de rapports et vues publics ou partagés. Chaque utilisateur conserve ses favoris, rapports privés et vues privées existants sur la destination.

## Repartir de zéro

Il n'existe pas d'« annulation d'import » intégrée. Pour réinitialiser une instance cible et réimporter de zéro, redémarrez-la une fois avec `RESET_DB=true` (supprime et recrée toutes les tables, puis relance l'amorçage des données), puis repassez à `RESET_DB=false` **avant** le redémarrage suivant afin de ne pas effacer les données fraîchement importées.

## Permissions

Le transfert de workspace est gardé par deux permissions dédiées, toutes deux accordées aux administrateurs :

- `admin.export_workspace` — exporter le bundle.
- `admin.import_workspace` — prévisualiser et appliquer un import.

Seul Admin peut importer des modifications de l’organigramme **Organization**, de ses affectations de parties prenantes ou de ses rôles de poste. Workspace Transfer transporte les indicateurs de rôle de poste et l’état des branches orphelines. Si un rôle du bundle ne contient pas cet indicateur, il est importé avec l’indicateur désactivé. Un import ne peut ni reconnecter une branche suspendue pour l’héritage de visibilité ni modifier l’activation des cônes de visibilité dans la destination. Lorsque les cônes seront disponibles, Admin peut reprendre l’héritage d’une branche orpheline en la rattachant explicitement à un parent actif valide de l’organigramme.
