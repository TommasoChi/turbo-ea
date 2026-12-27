# Diagrammes ArchiMate

L'éditeur **ArchiMate** dessine des diagrammes [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/) au-dessus de vos fiches : vous placez des éléments de la notation standard (Business Process, Application Component, Node, etc.), vous les reliez par les relations que le langage autorise et, si vous le souhaitez, vous liez chaque élément à une fiche de votre inventaire. Un diagramme est stocké sous la forme d'un **ArchiMate Model Exchange File** (le format XML de The Open Group, version 3.1) ; il peut donc être échangé avec d'autres outils ArchiMate.

Le module est désactivé par défaut. Lorsqu’il est activé, vos permissions déterminent les diagrammes que vous pouvez ouvrir ou modifier. La publication et l’intégration ne sont pas disponibles.

La première ligne affiche le nom du diagramme, **Couleurs des fiches**, **Afficher sur la fiche** et **Synchroniser**. La seconde contient les outils de dessin, le zoom, l’export SVG et le panneau de propriétés. **Grille de points** affiche ou masque la grille de fond. Votre navigateur mémorise ce choix pour chaque diagramme.

## Activer le module

1. Ouvrez **Admin → Paramètres** et repérez la carte **Diagrammes ArchiMate** (à côté des autres interrupteurs de modules).
2. Activez-la. La carte affiche **ArchiMate est activé**.
3. Vous pouvez la désactiver à tout moment. Les diagrammes sont conservés ; tant que le module est désactivé, les pages sont inaccessibles et toute personne qui suit un lien direct voit l'espace réservé standard « module désactivé ».

## Ouvrir un diagramme

Tant que le module est activé, les diagrammes ArchiMate se créent et s'ouvrent depuis la page **Diagrammes** et depuis l'onglet **Ressources** de toute fiche qu'ils référencent. `/admin/architectureStudio` reste la liste de vos diagrammes ArchiMate, où vous pouvez les créer, les ouvrir et les supprimer ; il faut une permission sur au moins une couche ArchiMate et le module activé. Dans l'éditeur, **Retour** ramène à la page d'où vous venez.


### Vérifier la version ArchiMate

À côté du nom du diagramme, **ArchiMate 3.2** indique les règles de modélisation utilisées. Cette indication apparaît aussi dans une vue filtrée en lecture seule. Les diagrammes existants utilisent la version 3.2. La version reste fixe après la création, même si un administrateur change de catalogue. Le format d’échange XML reste en 3.1.

![ArchiMate 3.2](../assets/img/fr/122_archimate_editeur_version.png)

## Votre premier diagramme

Pour partir d’un paysage existant, ouvrez le [rapport des dépendances](reports.md) ou la section Dépendances d’une fiche. **Créer un diagramme ArchiMate natif** reprend les fiches et les relations vérifiées et les ouvre dans l’éditeur aux positions de la vue des dépendances. Une forme choisie à la création ne s’applique qu’à ce diagramme. Les modifications ultérieures des correspondances ne changent pas ses formes ni ses relations enregistrées.

Lors de la création d’un diagramme natif depuis la galerie, Architecture Studio, un livrable ou les dépendances, **Version ArchiMate** commence à **3.2**. **4.0** est désactivée jusqu’à la disponibilité de l’éditeur 4.0.

![ArchiMate 3.2 / 4.0](../assets/img/fr/121_archimate_creer_version.png)

1. Dans Architecture Studio, sélectionnez **Nouveau diagramme ArchiMate**, saisissez un **Nom**, gardez **3.2** et choisissez un [point de vue](#viewpoints). Choisissez le modèle **vide** ou l’un de ses exemples pour ouvrir l’éditeur.
2. **Déposez des éléments.** La palette liste les types d'éléments regroupés par couche (Stratégie, Métier, Application, Technologie, Physique, Motivation, Mise en œuvre et migration, Autre). Faites glisser une entrée sur le canevas, ou utilisez le clavier : placez-vous sur une entrée et appuyez sur **Enter** ou **Space** pour déposer l'élément au centre de la zone visible. Un nouvel élément ouvre aussitôt son nom en modification.
3. **Tracez une relation.** Sélectionnez un élément : le panneau contextuel qui l'entoure propose des entrées **Tracer** *relation*. Choisissez-en une, puis cliquez sur l'élément cible. Seules les paires que la table des relations ArchiMate autorise peuvent être reliées : une entrée n'est proposée que si le langage admet cette relation depuis cet élément vers au moins un type d'élément, et une cible que la table n'autorise pas est refusée. Sélectionnez une connexion pour changer son **type d'accès** (pour Access) ou son orientation (pour Association).
4. **Liez un élément à une fiche.** Sélectionnez l'élément et utilisez le panneau contextuel :
    - **Lier à une fiche** ouvre un sélecteur limité aux types de fiche qui correspondent à ce type d'élément (voir [La correspondance](#mapping)).
    - **Créer une fiche** demande un type de fiche et un nom, crée la fiche et la lie en une seule étape.
    - **Ouvrir la fiche liée** et **Délier la fiche** apparaissent dès qu'une fiche est liée.

    Les liens sont toujours explicites. Déposer un élément ne crée **jamais** de fiche, et retirer un élément du diagramme (**Retirer du diagramme**) ne supprime **jamais** une fiche. À l'enregistrement, l'ensemble des fiches auxquelles le diagramme est lié est synchronisé, comme pour les autres diagrammes.
5. **Enregistrez.** L'éditeur enregistre de lui-même trois secondes après votre dernière modification ; le bouton **Enregistrer** enregistre immédiatement. L'état affiche *Enregistrement…*, *Enregistré* ou *Modifications non enregistrées*.

!!! warning "Un enregistrement échoué reste affiché"
    Si un enregistrement échoue, l'erreur reste affichée avec un bouton **Réessayer**, le diagramme reste marqué comme non enregistré et rien n'est abandonné en silence. Quitter la page (fermer l'onglet, utiliser le bouton Précédent du navigateur ou ouvrir une autre page de l'application) alors que des modifications ne sont pas enregistrées, ou que leur enregistrement a échoué, demande d'abord une confirmation.

## Mettre en forme les formes et les relations

Sélectionnez une forme et ouvrez ses propriétés. **Couleur de la bordure** modifie le contour indépendamment du remplissage. Sous **Texte**, choisissez une police, une taille de 8 à 48 px et une couleur. Combinez les alignements horizontal et vertical pour positionner le nom. L’éditeur conserve le nom complet même si seule une partie tient dans la forme. Chaque occurrence d’un même élément peut avoir son propre style.

![Propriétés de l’objet : bordure, couleur du texte et alignement](../assets/img/fr/118_archimate_style_objet.png)

Sélectionnez une relation pour régler la **Couleur de la ligne**, pointe de flèche comprise. Faites glisser son nom pour déplacer le texte sans déplacer la ligne ni ses extrémités. Appuyez sur **Esc** pour annuler le déplacement. Lorsque le nom a le focus, les flèches le déplacent par petits pas. Double-cliquez pour le modifier.

Cliquez avec le bouton droit sur la ligne ou son nom et choisissez **Horizontal** ou **Vertical**. Les mêmes choix apparaissent dans le panneau de propriétés après un clic simple. Une relation sans nom doit d’abord recevoir un nom. **Recentrer le nom** supprime le décalage tout en conservant l’orientation. **Droit** et **Orthogonal** ne modifient que le tracé.

![Propriétés d’une relation avec un nom vertical déplacé](../assets/img/fr/119_archimate_nom_relation.png)

Lorsque vous sélectionnez plusieurs formes ou relations, **Mixte** indique des valeurs différentes. Seuls les réglages modifiés s’appliquent à la sélection. **Réinitialiser le style** restaure l’apparence par défaut tout en conservant le tracé et le nom local.

## Examiner les changements de l’inventaire avec la synchronisation

Utilisez **Synchroniser** pour comparer le diagramme enregistré à l’inventaire et aux correspondances actuelles. L’éditeur enregistre d’abord les modifications en attente et suspend la modification pendant la revue. Une forme ou une ligne estompée peut signaler un lien manquant ou une différence. Si la vérification de l’inventaire échoue, choisissez **Relancer la vérification de l’inventaire** avant de décider des modifications.

La revue s’ouvre sans proposition sélectionnée. Sélectionnez les modifications souhaitées.

| Groupe | Effet de la confirmation |
|---|---|
| Inventaire → diagramme | **Actualiser le nom** copie le nom actuel de la fiche sur la forme sélectionnée. La fiche et les autres occurrences conservent leurs noms. |
| Correspondance → diagramme | Met à jour une forme ou une relation selon la correspondance actuelle. Choisissez un type compatible si demandé. Une modification structurelle partagée avec une autre vue peut être bloquée. |
| Diagramme → inventaire | Lie une ligne à une relation existante ou crée une relation autorisée entre les fiches liées. Vérifiez le sens dans l’inventaire et les attributs requis. |

![Revue de synchronisation avec propositions distinctes pour le diagramme et l’inventaire](../assets/img/fr/116_archimate_sync_revision.png)

**Détacher la référence** conserve la ligne dans le diagramme et laisse intacte la relation de l’inventaire. **Conserver uniquement dans le diagramme** exclut une ligne non liée de la synchronisation. Pour la réexaminer plus tard, sélectionnez-la puis choisissez **Inclure dans la synchronisation**.

Choisissez **Résumé** pour vérifier le nombre de modifications du diagramme, de liens et de nouvelles relations d’inventaire à appliquer. **Retour** conserve votre sélection. **Annuler** quitte la revue avant l’envoi. **Confirmer** applique ensemble les éléments sélectionnés. Si un autre utilisateur a enregistré une révision différente, examinez-la avant de réessayer.

![Confirmation du nombre de modifications, liens et nouvelles relations](../assets/img/fr/117_archimate_sync_confirmation.png)

!!! warning "Annuler ne modifie que le dessin"
    Annuler restaure le diagramme précédent. Les relations créées dans l’inventaire y restent. Si une soumission perd sa connexion, la modification reste verrouillée jusqu’à ce que le résultat soit connu. Utilisez **Réessayer** pour vérifier le même envoi.

### Permissions sur les fiches

Le résumé de la fiche liée est en lecture seule. Choisissez **Ouvrir la fiche liée** pour modifier la fiche avec vos permissions habituelles. Une personne pouvant modifier le diagramme mais seulement lire la fiche peut néanmoins actualiser le nom sur une forme. La création d’une relation d’inventaire exige une permission distincte.

Si une fiche référencée dans le modèle devient indisponible, le diagramme s’ouvre en vue filtrée et en lecture seule. Les éléments masqués et leurs connexions sont omis. Une association qui existe uniquement dans la base de données, hors du modèle, ne bloque pas à elle seule la modification.

![Diagramme filtré montrant le contenu accessible à la personne qui le consulte](../assets/img/fr/120_archimate_vue_filtree.png)

## Points de vue {#viewpoints}

Un **point de vue** (viewpoint) est une sélection prédéfinie de types d'éléments et de relations ArchiMate, adaptée à un public ou à une préoccupation. Chaque diagramme ArchiMate est créé dans un point de vue, et celui-ci détermine les types d'éléments que la palette propose.

- **Choisir un point de vue.** Le sélecteur liste le catalogue. Choisissez un point de vue, puis son modèle **vierge** ou l'un de ses **exemples** (un diagramme prêt à l'emploi). Le modèle devient le contenu du diagramme dès le premier enregistrement.
- **Fiches liées.** Le champ **Fiches liées** du sélecteur propose les fiches dont le type correspond à un élément autorisé par le point de vue. Chaque fiche sélectionnée est dessinée comme un nœud de cet élément dans le modèle.
- **La palette.** L'éditeur ne propose que les types d'éléments autorisés par le point de vue, ainsi que la couche **Autre** (Grouping, Location et les jonctions), que chaque point de vue conserve. Un diagramme créé avant les points de vue n'en a aucun et propose la palette complète.

Le catalogue se gère dans **Admin → Métamodèle → Architecture Studio → Catalogue des points de vue**. Chaque ligne affiche l'icône, le nom, la couche, les domaines, la mention intégré ou personnalisé, le statut et le nombre d'objets autorisés. Les points de vue masqués restent dans la liste, estompés.

- **Les points de vue intégrés** ne peuvent pas être supprimés. **Supprimer** les masque, et l'icône en forme d'œil les rétablit.
- **Les points de vue personnalisés** peuvent être supprimés, sauf si un diagramme les utilise : le serveur le refuse et indique le nombre de diagrammes concernés.
- **Les domaines** (business, application, technologie) déterminent sous lequel des trois onglets ArchiMate un point de vue est proposé. Un point de vue peut figurer sous plusieurs domaines. La **couche** est une classification unique, affichée dans le catalogue.
- **Les objets autorisés** sont les objets d'entreprise que le point de vue dessine (voir [Objets d'entreprise](#enterprise-objects)).
- **Les exemples** sont importés sous forme de fichier Archi `.archimate` ou de XML ArchiMate Exchange. Chaque fichier est d'abord vérifié : un fichier comportant des problèmes est refusé, et la boîte de dialogue liste ces problèmes.

![Le catalogue des points de vue ArchiMate](../assets/img/fr/110_admin_archimate_points_de_vue.png)

Le [serveur MCP](../admin/mcp.md) expose le même catalogue aux assistants, par `list_viewpoints`.

## Objets d'entreprise {#enterprise-objects}

Un **objet d'entreprise** (Enterprise Object) est un type d'élément que l'éditeur peut dessiner. Le registre en contient deux sortes :

- Les objets **standard** sont les types d'éléments du format d'échange de The Open Group. Leurs noms sont figés, et vous pouvez les masquer. **Grouping** est verrouillé : il ne peut pas être modifié et n'a aucune correspondance de fiche.
- Les objets **personnalisés** sont ajoutés par un administrateur avec **Nouvel objet d'architecture**. Chacun exige une clé qui n'est pas un nom d'élément ArchiMate, un nom, et éventuellement une description, une icône, une couleur, une couche et un aspect (passif, comportemental ou actif). Un objet personnalisé est dessiné comme une boîte générique portant son nom.

Les objets d'entreprise ne peuvent pas être supprimés : masquez-les. Un objet masqué quitte la palette de dessin et reste dans la liste d'administration.

Les **correspondances de fiches** relient les types de fiche aux objets. Dans **Admin → Métamodèle → Architecture Studio → Mappage des fiches**, ouvrez une ligne avec **Modifier les mappages de fiches**, ajoutez un **Type de fiche** et, si vous le souhaitez, l'un de ses sous-types (**Tous les sous-types** si aucun n'est choisi), puis retirez une correspondance avec son bouton de suppression. Le sélecteur de liens de l'éditeur ne propose que les fiches dont le type correspond à l'élément. Un objet verrouillé n'a pas de commande de correspondance.

Pour la [Layered Dependency View](reports.md#layered-dependency-view-vue-de-dependances-par-couches), ouvrez **Modifier les mappages de fiches**, choisissez **Forme par défaut** à côté du type ou du sous-type de fiche, sélectionnez un objet puis cliquez sur **Enregistrer la valeur par défaut**. Un seul objet admissible est utilisé automatiquement. Si plusieurs objets correspondent, le choix d’une valeur par défaut laisse les autres correspondances disponibles. Si plusieurs objets correspondent, enregistrer **Aucune par défaut** laisse la fiche en notation standard jusqu’à ce qu’un administrateur choisisse une forme. Une correspondance exacte du sous-type prévaut sur celle de tous les sous-types, même lorsque ses objets sont masqués.

!!! note "Objets personnalisés dans un fichier Exchange"
    Un objet d'entreprise personnalisé est enregistré dans le fichier Exchange comme une **Note** (un Label) ; il revient donc sous la forme d'une simple note portant son nom. Son type, son icône et sa couleur ne sont pas conservés. Voir [Limites connues](#known-limits).

## La correspondance {#mapping}

La **correspondance** (mapping) indique à quel concept ArchiMate correspond un type de fiche, un sous-type ou un type de relation de Turbo EA. L'éditeur la lit pour décider quelles fiches peuvent être liées à quel élément. Les types de fiche et les sous-types atteignent un élément par les correspondances de leurs [objets d'entreprise](#enterprise-objects). Chaque type de relation porte une relation ArchiMate ; une relation porte en outre un **indicateur de sens** (lorsqu'il est activé, la relation ArchiMate est tracée de la fiche cible vers la fiche source ; par exemple « Organisation *utilise* Application » est une relation ArchiMate *Serving* de l'application vers l'organisation) et, pour Access, un **type d'accès**.

!!! note
    Le tableau présente les formes préférées pour les nouvelles installations. Les mises à niveau conservent vos correspondances et préférences existantes. Dans **Admin → Métamodèle**, **Types de fiche** et **Architecture Studio → Mappage des fiches** partagent la même forme préférée pour tous les sous-types ou pour un sous-type donné. Voir [Correspondance ArchiMate](../admin/metamodel.md#archimate-mapping) pour un exemple et [Couleur du type](../admin/metamodel.md#type-color) pour l’aperçu de la palette. Les correspondances de types de relation se modifient dans **Admin → Métamodèle → Relations**, dans la boîte d’édition du type de relation (voir [Correspondance ArchiMate](../admin/metamodel.md#archimate-mapping)). Utilisez **Synchroniser** pour examiner une relation tracée avant de la lier à l’inventaire ou de créer une relation.

Les noms d'éléments et de relations sont ceux du format d'échange de The Open Group. Un sous-type sans correspondance propre hérite de la forme de son type de fiche. Vous pouvez toujours lier les fiches aux autres éléments proposés à l’origine, notamment `Assessment` pour Jalon de valeur, `Grouping` pour Plateforme et `BusinessActor` pour Organisation. Une fiche d'un sous-type peut être liée aux éléments mappés à ce sous-type et à ceux mappés à son type de fiche.

### Types de fiche et sous-types

| Type de fiche | Élément ArchiMate |
|---|---|
| Objectif | `Goal` |
| Objectif › Objectif métier | `Goal` |
| Objectif › Jalon de valeur | `Value` |
| Plateforme | `TechnologyService` |
| Plateforme › Numérique | `ApplicationCollaboration` |
| Plateforme › Technique | `TechnologyService` |
| Initiative | `WorkPackage` |
| Organisation | `Stakeholder` |
| Organisation › Unité métier | `BusinessActor` |
| Organisation › Client | `BusinessActor` |
| Organisation › Entité juridique | `BusinessActor` |
| Organisation › Région | `Location` |
| Capacité métier | `Capability` |
| Contexte métier | `BusinessService` |
| Contexte métier › Processus | `BusinessProcess` |
| Contexte métier › Chaîne de valeur | `ValueStream` |
| Contexte métier › Parcours client | `BusinessProcess` |
| Contexte métier › Produit métier | `Product` |
| Contexte métier › Capacité ESG | `Capability` |
| Processus métier | `BusinessProcess` |
| Processus métier › Catégorie de processus | `BusinessFunction` |
| Processus métier › Groupe de processus | `BusinessFunction` |
| Application | `ApplicationComponent` |
| Interface | `ApplicationInterface` |
| Objet de données | `BusinessObject` |
| Composant IT | `Node` |
| Composant IT › Logiciel | `SystemSoftware` |
| Composant IT › Matériel | `Device` |
| Composant IT › SaaS | `TechnologyService` |
| Composant IT › PaaS | `TechnologyService` |
| Composant IT › IaaS | `TechnologyService` |
| Composant IT › Service | `TechnologyService` |
| Composant IT › Modèle IA | `SystemSoftware` |
| Catégorie technologique | `Grouping` |
| Fournisseur | `BusinessActor` |

### Types de relation

Pour une relation Access, `crud` signifie que le type d'accès suit les indicateurs Create/Read/Update/Delete de la relation elle-même : la lecture seule donne Read, toute création, mise à jour ou suppression donne Write, les deux donnent Read/Write et aucune donne Access simple. Les relations « succède à » existent pour chaque type de fiche qui en possède et correspondent à Association, sauf celle de Business Context, qui a sa propre ligne dans le tableau.

| Relation | Relation ArchiMate | Remarque |
|---|---|---|
| Objectif → Capacité métier, *améliore* | `Association` | — |
| Plateforme → Objectif, *prend en charge* | `Influence` | — |
| Plateforme → Application, *exécute* | `Aggregation` | — |
| Plateforme → Composant IT, *implémente* | `Aggregation` | — |
| Initiative → Objectif, *prend en charge* | `Influence` | — |
| Initiative → Plateforme, *affecte* | `Association` | — |
| Initiative → Capacité métier, *améliore* | `Association` | — |
| Initiative → Application, *affecte* | `Association` | — |
| Initiative → Interface, *affecte* | `Association` | — |
| Initiative → Objet de données, *affecte* | `Association` | — |
| Initiative → Composant IT, *affecte* | `Association` | — |
| Organisation → Objectif, *possède* | `Association` | — |
| Organisation → Initiative, *possède* | `Assignment` | — |
| Organisation → Contexte métier, *possède* | `Association` | — |
| Organisation → Application, *utilise* | `Serving` | dessinée de la cible vers la source |
| Organisation → Composant IT, *possède* | `Association` | — |
| Application → Capacité métier, *prend en charge* | `Realization` | — |
| Application → Contexte métier, *prend en charge* | `Association` | — |
| Application → Interface, *fournit / consomme* | `Association` | — |
| Application → Objet de données, *CRUD* | `Access` | type d'accès tiré des indicateurs CRUD |
| Application → Composant IT, *utilise* | `Serving` | dessinée de la cible vers la source |
| Composant IT → Catégorie technologique, *appartient à* | `Aggregation` | dessinée de la cible vers la source |
| Composant IT → Plateforme, *implémente* | `Aggregation` | dessinée de la cible vers la source |
| Interface → Objet de données, *transfère* | `Association` | — |
| Interface → Composant IT, *utilise* | `Association` | — |
| Fournisseur → Initiative, *prend en charge* | `Association` | — |
| Fournisseur → Application, *propose* | `Association` | — |
| Fournisseur → Composant IT, *propose* | `Association` | — |
| Contexte métier → Capacité métier, *est associé à* | `Association` | — |
| Processus métier → Capacité métier, *prend en charge* | `Realization` | — |
| Processus métier → Application, *est pris en charge par* | `Serving` | dessinée de la cible vers la source |
| Processus métier → Objet de données, *utilise* | `Access` | type d'accès tiré des indicateurs CRUD |
| Processus métier → Composant IT, *utilise* | `Serving` | dessinée de la cible vers la source |
| Processus métier → Processus métier, *dépend de* | `Association` | — |
| Processus métier → Processus métier, *appelle* | `Triggering` | — |
| Processus métier → Organisation, *appartient à* | `Assignment` | dessinée de la cible vers la source |
| Processus métier → Initiative, *est affecté par* | `Association` | — |
| Processus métier → Objectif, *prend en charge* | `Influence` | — |
| Processus métier → Contexte métier, *réalise* | `Realization` | — |
| Objectif → Contexte métier, *est un objectif pour* | `Association` | — |
| Objet de données → Objet de données, *est lié à* | `Association` | — |
| Contexte métier → Contexte métier, *succède à* | `Triggering` | dessinée de la cible vers la source |

Cliquez avec le bouton droit sur un connecteur et choisissez **Droit** ou **Orthogonal**. Le tracé est conservé quand vous déplacez un nœud et après avoir enregistré puis rouvert le diagramme.

## Le fichier Exchange {#exchange-file}

La barre d'outils propose **Exporter en fichier Exchange** et **Importer un fichier Exchange**, ainsi que **Exporter en SVG** pour obtenir une image.

- **Exporter** télécharge le diagramme sous forme d'ArchiMate Model Exchange File (`.xml`, format 3.1).
- **Importer** remplace tout le contenu du diagramme ouvert, après confirmation (**Remplacer le diagramme ?**). Les diagrammes créés avec d'autres outils (comme Archi) peuvent être lus s'ils respectent le format de The Open Group.
- Le XML natif ArchiMate Exchange est limité à **10 MiB** (10 485 760 octets UTF-8) pour toutes les vues du fichier. Cette limite vaut pour l’importation, la validation, l’aperçu et l’application de la synchronisation. Les fichiers contenant une déclaration DOCTYPE ou d’entité sont refusés.
- Les [diagrammes DrawIO](diagrams.md) utilisent un autre format, même en notation ArchiMate.

**Ce qui n'est pas conservé à l'importation :**

- **Dossiers** (la section `organizations`) : ils sont abandonnés et l'éditeur vous le signale.
- **Notes, groupes et connexions simples** venant d'autres outils : les étiquettes et conteneurs sans élément derrière eux, ainsi que les connexions sans relation, sont ignorés.
- **Types de propriété autres que string** : chaque définition de propriété est lue comme une chaîne de caractères.
- **Autres langues d'un nom** : un seul nom est conservé par élément, relation et vue.
- D’autres outils peuvent ignorer les réglages de texte par occurrence, les noms locaux et les positions des libellés de relation de Turbo EA. Turbo EA les conserve dans ses propres fichiers Exchange.

## Vérifier le modèle

Le bouton **Vérifier le modèle** de la barre d'outils envoie le diagramme courant au serveur, qui le valide selon les règles d'échange de The Open Group et liste chaque problème trouvé (100 au maximum). Chaque message porte un code ; le symbole `…` représente le nom ou l'identifiant concerné :

| Code | Message |
|---|---|
| `too_large` | Le modèle XML dépasse 10 MiB en UTF-8. |
| `xml_invalid` | Le modèle n'est pas un XML bien formé. |
| `dtd_forbidden` | Les déclarations DOCTYPE et d'entité ne sont pas autorisées. |
| `wrong_root` | L'élément racine n'est pas un modèle ArchiMate. |
| `missing_identifier` | Un élément, une relation ou un nœud du diagramme n'a pas d'identifiant. |
| `unknown_element_type` | Type d'élément inconnu : … |
| `unknown_relationship_type` | Type de relation inconnu : … |
| `unknown_access_type` | Type d'accès inconnu sur … |
| `duplicate_identifier` | Identifiant en double : … |
| `dangling_source` | La relation … part d'un élément qui n'existe pas. |
| `dangling_target` | La relation … aboutit à un élément qui n'existe pas. |
| `relationship_not_allowed` | ArchiMate n'autorise pas la relation … : ni entre ces deux éléments, ni d'une relation vers elle-même. |
| `dangling_element_ref` | Le nœud de diagramme … représente un élément qui n'existe pas. |
| `dangling_relationship_ref` | La connexion de diagramme … représente une relation qui n'existe pas. |
| `connection_endpoint_mismatch` | La connexion de diagramme … ne relie pas les nœuds de sa relation. |

La vérification des relations refuse aussi une relation qui pointe vers une autre relation, sauf s'il s'agit d'une Association, d'une Aggregation ou d'une Composition. S'il n'y a rien à signaler, la boîte de dialogue indique **Aucun problème détecté.**

## Raccourcis clavier

Appuyez sur **Raccourcis clavier** dans la barre d'outils pour afficher la liste. Cliquez d'abord sur le canevas pour qu'il ait le focus.

| Action | Raccourci |
|--------|-----------|
| Annuler | `Ctrl+Z` |
| Rétablir | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Copier | `Ctrl+C` |
| Coller | `Ctrl+V` |
| Supprimer | `Delete` / `Backspace` |
| Renommer | `F2` / `Enter` |
| Tout sélectionner | `Ctrl+A` |
| Zoom avant | `Ctrl++` |
| Zoom arrière | `Ctrl+-` |
| Ajuster à l'écran | `Ctrl+0` |

Dans la palette, `Enter` ou `Space` sur une entrée ayant le focus dépose cet élément.

## Limites connues {#known-limits}

- **Une seule vue est modifiée par fichier.** Si un fichier importé contient plusieurs vues, la première est modifiée et les autres sont conservées intactes à l'enregistrement.
- **Les relations entre relations** (une Association, Aggregation ou Composition qui pointe vers une autre relation) sont lues et écrites, et le vérificateur les accepte, mais elles ne sont pas dessinées.
- **Tracer une relation nécessite la souris.** Le clavier permet de déposer des éléments, pas de les relier.
- **Les dépôts au clavier s'empilent.** Chaque élément déposé avec `Enter` ou `Space` arrive au centre de la zone visible ; les dépôts successifs se superposent donc jusqu'à ce que vous les déplaciez.
- **Pas encore de publication.** Les diagrammes ArchiMate ne peuvent être ni publiés ni intégrés ; vous pouvez les ouvrir depuis **Diagrammes**, Architecture Studio ou une fiche liée.
- **Les jonctions (junctions) n'ont pas d'étiquette.** Une jonction And ou Or est un simple point.
- Les administrateurs modifient les [correspondances de types de relation](#mapping) dans le métamodèle. Les dossiers sont abandonnés à l'importation (voir [Le fichier Exchange](#exchange-file)), et un objet d'entreprise personnalisé est enregistré comme une simple note (voir [Objets d'entreprise](#enterprise-objects)).

---

ArchiMate® est une marque déposée de The Open Group. Turbo EA dessine la notation ArchiMate et n'est pas certifié par The Open Group.
