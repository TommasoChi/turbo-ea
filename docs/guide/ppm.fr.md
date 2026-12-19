# Liste principale des projets (PML)

Ouvrez **Gestion de projet → Liste des projets** dans le menu principal pour suivre les fiches Initiative, les budgets, les risques, les tâches et les échéances. Cela ouvre l'espace de travail Project Master List existant, qui réunit rapports de statut, suivi financier et vues Gantt.

La page d'accueil compte deux onglets : **Coût de réalisation**, le premier et celui sur lequel elle s'ouvre, et **Portefeuille**, le tableau des initiatives. Un lien vers `/ppm` sans onglet, ou avec un onglet inconnu, ouvre Coût de réalisation ; le tableau Portefeuille se trouve à `/ppm?tab=portfolio`.

!!! note
    Le module PML peut être activé ou désactivé par un administrateur dans les [Paramètres](../admin/settings.md). Lorsqu'il est désactivé, la navigation et les fonctionnalités PML sont masquées.

## Coût de réalisation {: #build-cost }

![Rapport PML Coût de réalisation](../assets/img/fr/107_ppm_cout_realisation.png)

**Coût de réalisation** présente ce que coûte le portefeuille d'initiatives, réparti par Fournisseur, avec le montant ERP imputé. Il s'agit du même rapport que l'entrée **Coût de réalisation** du menu **Rapports**, qui l'ouvre à `/reports/build-cost` (l'entrée est masquée lorsque PML est désactivé). Le rapport **Coûts d'exploitation** du même menu ne couvre que les applications et les composants IT ; les deux ne concordent pas volontairement, car Coût de réalisation établit ses rapports par initiative.

Le rapport ne liste **que les initiatives dont vous pouvez voir les coûts**, et seulement les actives : une initiative archivée n'est pas comptée. Chaque initiative ne compte que **ses propres** lignes. Une initiative parente n'additionne pas les initiatives qui se trouvent en dessous, et la page le précise sous les tuiles. Chaque total est la somme des initiatives listées par le rapport. Si vous ne voyez les coûts d'aucune initiative, le rapport affiche *Aucune initiative à présenter.* et ne dit rien sur les droits d'accès.

### Barre d'outils

- **Toutes les fiches** — restreint le rapport aux initiatives que vous choisissez. Leurs initiatives enfants sont incluses également.
- **Time Travel** — l'exercice, avec l'exercice en cours sélectionné au départ. Il propose les années qui comportent des lignes (voir [Exercices](#build-cost-fiscal-years)).
- **Filtres** — les champs de l'Initiative et les fiches liées, comme sur le tableau de bord du Portefeuille, avec **Inclure les sous-fiches**. Les tags ne sont pas proposés. Les filtres sont appliqués par le serveur, de sorte qu'un chiffre et la liste qu'il additionne concordent toujours.

Utilisez la barre de titre pour imprimer le rapport ou l'enregistrer comme rapport sauvegardé.

### Exercices {: #build-cost-fiscal-years }

Chaque ligne appartient à l'année à laquelle elle est datée : une ligne budgétaire à son exercice, une ligne de coût ainsi que son montant ERP à sa date. Une initiative compte dans l'année choisie lorsqu'elle y possède une ligne. Budget et coût ne sont jamais mélangés entre exercices dans un même chiffre. Les exercices commencent au mois défini dans les [Paramètres](../admin/settings.md#fiscal-year-start).

- **Postes de coût sans date** n'appartiennent à aucun exercice. Leur total figure dans une note : *Postes de coût sans date : …, hors de tout exercice*.
- **L'exercice prévisionnel** (l'exercice en cours + 1) est également proposé. Coûts et ERP y affichent zéro, et une note le signale.

### Restriction par Fournisseur

Le filtre **Fournisseur** restreint les lignes, et pas seulement les initiatives. Avec un Fournisseur choisi, le rapport conserve les initiatives qui lui sont liées et ne compte que les lignes de ce Fournisseur, si bien que le total se lit *combien va à ce Fournisseur*. Chaque poste de coût a un **Fournisseur effectif** : son propre Fournisseur, ou sinon le Fournisseur de sa ligne budgétaire, c'est-à-dire le Fournisseur parent.

- Une ligne budgétaire compte lorsque son Fournisseur fait partie des Fournisseurs choisis.
- Une ligne de coût et son montant ERP comptent lorsque le Fournisseur de leur ligne budgétaire, ou leur Fournisseur effectif, fait partie des Fournisseurs choisis.

Ainsi, avec un Fournisseur **parent** choisi, ses lignes budgétaires comptent, de même que les lignes de coût de ce Fournisseur et de ses enfants. Avec un Fournisseur **enfant** choisi, les lignes de coût de ce Fournisseur comptent, mais aucune ligne budgétaire, car le budget est porté par le Fournisseur parent. Dans ce cas, une note sur la page le signale : le Fournisseur enfant s'affiche sans budget, et Budget consommé ainsi qu'Initiatives au-delà du budget s'affichent alors sans budget. Un Fournisseur que vous ne pouvez pas lire est affiché comme *Non renseigné* et ne correspond à rien. Chaque autre filtre sélectionne des initiatives et conserve toutes leurs lignes.

### Tuiles d'indicateurs

| Tuile | Signification |
|------|---------|
| **Initiatives** | Le nombre d'initiatives du rapport |
| **Budget alloué** | Lignes budgétaires de l'année |
| **Coût total alloué** | Coût réel des lignes de coût |
| **ERP total** | Montants ERP des lignes de coût datées de l'année |
| **Budget consommé** | Coût ÷ budget, en pourcentage. Avec un budget de 0, la tuile affiche *n/d* |
| **Budget restant** | Budget − coût |
| **Initiatives au-delà du budget** | Initiatives dont le coût est supérieur au budget. Avec un budget de 0, une initiative avec un coût quelconque compte comme au-delà du budget |

Une seconde ligne donne une **estimation de la valeur acquise** pour l'ensemble du portefeuille : **CPI**, **EAC** et **Écart à l'achèvement**, avec les mêmes formules que l'onglet **Budget et coûts** d'une initiative. Chaque tuile porte un **(i)** qui affiche la formule, un exemple chiffré et le nombre d'initiatives exclues. Le CPI du portefeuille est la somme de la valeur acquise divisée par la somme des coûts, sur les initiatives qui ont un Achèvement (0 % inclus), un coût et un budget ; l'EAC et l'écart à l'achèvement utilisent le budget de ces mêmes initiatives. La ligne couvre les initiatives du rapport qui ont au moins une ligne comptée sur n'importe quel exercice, et utilise les totaux cumulés, elle ne suit donc pas l'exercice. Chaque initiative ne compte que ses propres lignes, si bien que le CPI d'un programme peut différer ici de celui de sa page. Sans rien à calculer, ou avec un CPI de 0, une tuile affiche *n/d*.

### Graphiques

La vue **Graphiques** comporte trois graphiques. Le sous-titre de chaque graphique indique la question à laquelle il répond.

- **Où va le coût, par Fournisseur parent** (anneau) — le coût total, réparti selon le Fournisseur de la ligne budgétaire. Un coût sans Fournisseur, et un Fournisseur que vous ne pouvez pas lire, sont classés dans *Non renseigné*, de sorte que les segments totalisent le coût total.
- **Quels Fournisseurs reçoivent l'argent** (barres, triées) — le coût total que reçoit chaque Fournisseur effectif. Les six plus grands Fournisseurs sont affichés, le reste est regroupé sous *Autres*.
- **Budget, coût et ERP par initiative** (barres, pleine largeur) — les dix initiatives au coût le plus élevé, avec leurs montants de budget, de coût et d'ERP côte à côte.

Cliquez sur une entrée de la légende d'un graphique pour masquer ou afficher sa série ; les totaux suivent les séries affichées.

Cliquez sur un segment d'anneau, une barre du graphique des Fournisseurs ou une barre du graphique des initiatives pour restreindre la [liste des initiatives](#build-cost-list) ci-dessous aux initiatives sous-jacentes.

**Avoirs.** Le coût réel d'une ligne de coût peut être négatif. Les tuiles et les barres utilisent les montants nets. Un anneau omet chaque segment dont le net est nul ou négatif, et une note sous l'anneau énumère ces segments avec leurs montants.

### Vue radar {: #build-cost-radar }

À côté de **Graphiques**, la **Vue radar** présente le même rapport sous forme de deux radars, l'un au-dessus de l'autre. **Tableau** ouvre la [vue Tableau](#build-cost-table). Chaque axe correspond à une valeur du champ choisi, et l'anneau extérieur constitue l'échelle.

![Vue radar du coût de réalisation](../assets/img/fr/108_ppm_cout_realisation_radar.png)

**Où va l'argent** (le premier radar) compare les axes selon l'indicateur choisi :

- **Axes radiaux** — les axes. Choisissez un champ d'Initiative à valeurs uniques, **Fournisseur** ou **Organisation**.
- **Indicateur** — le nombre d'initiatives, le montant **Budget**, **Coût** ou **ERP**.
- **Séries** — les polygones colorés. Choisissez **Catégorie** ou un champ de sélection, ou un champ calculé de texte, des lignes budgétaires et de coût. Chaque série est empilée sur son axe. Cliquez sur une entrée de la légende pour la masquer ou l'afficher ; les axes suivent les séries visibles.
- **Échelle** — **Total** (l'indicateur additionné sur tous les axes) ou **Sous-total** (le plus grand axe).

**Comment c'est réparti** (le second radar) utilise le même indicateur et les mêmes polygones empilés, avec ses propres séries :

- **Axes radiaux** et **Indicateur** — partagés avec le premier radar : modifier l'un des deux dans l'un ou l'autre radar les modifie dans les deux.
- **Séries** — les polygones colorés. Choisissez l'un des champs proposés pour les axes (la même liste que Axes radiaux).
- **Échelle** — la sienne, **Total** ou **Sous-total**.

Cliquez sur un nom d'axe, un polygone ou une barre d'un radar pour restreindre la [liste des initiatives](#build-cost-list) ci-dessous aux initiatives sous-jacentes.

Sous chaque radar, **Min** et **Max** indiquent l'axe le plus bas et le plus haut avec leur valeur, et l'**écart** est le maximum divisé par le minimum. Seuls les axes supérieurs à zéro sont lus ; les axes à zéro ou en dessous sont listés sous le radar. Lorsqu'aucun axe n'est supérieur à zéro, l'écart affiche *n/d*.

**Règles de comptage**

- Les axes **Fournisseur** utilisent le Fournisseur de chaque ligne, comme dans la restriction par Fournisseur ci-dessus : une ligne budgétaire compte pour son propre Fournisseur, une ligne de coût et son montant ERP pour leur Fournisseur effectif. Rien n'est compté deux fois, de sorte que les axes totalisent l'indicateur.
- Les axes **Organisation** placent chaque initiative sous une seule Organisation, la première à laquelle elle est liée.
- **Nombre d'initiatives** compte une initiative une fois dans chaque série où elle possède une ligne. Une initiative dont les lignes figurent dans deux séries compte dans les deux, si bien que le total empilé peut dépasser le nombre d'initiatives.
- Une ligne de coût reprend les valeurs de sa ligne budgétaire, et son montant ERP reprend les valeurs de sa ligne de coût. Une série par poste de coût range les lignes budgétaires dans *Non renseigné*.

S'il y a moins de trois axes, un radar ne peut pas être tracé : des barres groupées le remplacent, avec la même légende et les mêmes Min et Max.

Les réglages de la vue et des sélecteurs des deux radars sont enregistrés avec le rapport, de sorte qu'un rapport sauvegardé se rouvre dans la même vue. Un champ qui n'existe plus revient à sa valeur par défaut. La sélection de la légende n'est pas enregistrée.

### Liste des initiatives {: #build-cost-list }

Sous les graphiques et les radars, une liste présente les initiatives du rapport avec leur **Budget**, leur **Coût** et leur **ERP** pour l'année, ainsi que leurs dates. Le nom renvoie à la fiche. Cliquez sur un élément d'un graphique ou d'un radar pour filtrer la liste : une pastille indique la sélection, et son **×** l'efface. Cliquez à nouveau sur le même élément, ou changez de vue, pour l'effacer également. La sélection n'est pas enregistrée avec le rapport.

### Vue Tableau {: #build-cost-table }

**Tableau** liste les initiatives du rapport, une par ligne, avec **Nom**, **ID** et chaque champ du type de fiche Initiative, dans l'ordre de la page de la fiche. Les champs de coût n'apparaissent que si vous êtes autorisé à voir les coûts. Le tableau défile latéralement. La vue est enregistrée avec le rapport, et **Réinitialiser** revient aux Graphiques.

!!! tip
    Le plan d'un projet (lots de travaux, jalons, tâches et dépendances, avec leurs références externes), les rapports de statut, les risques et les commentaires de tâches peuvent aussi être lus et tenus à jour depuis un assistant IA via le [serveur MCP](../admin/mcp.md#available-capabilities), avec les mêmes permissions `ppm.view` / `ppm.manage`. Chaque modification est d'abord prévisualisée ; les lots de travaux, tâches, rapports et risques ne se suppriment qu'ici.

## Tableau de Bord du Portefeuille

![Tableau de bord du portefeuille PML](../assets/img/fr/40_ppm_portefeuille.png)

L'onglet **Portefeuille** (`/ppm?tab=portfolio`) est le tableau de bord principal du PML. Il propose :

- **Barre KPI** — Le nombre d'initiatives, leur budget total (lorsque les coûts vous sont affichés) et combien sont En bonne voie, À risque et Hors piste pour le calendrier. Les chiffres suivent le portefeuille : la recherche, le choix du sous-type et la section **Filtres** les restreignent aux initiatives que vous consultez
- Le portefeuille interne affiche le **Prévisionnel** et le **Réel** sur la même échelle trimestrielle. Une date unique apparaît comme un repère. Les dates exactes sont affichées selon les droits. Le portefeuille public présente le prévisionnel.
- **Colonne Dates** — À côté de chaque initiative, une ligne **Plan** avec ses trimestres et une ligne **Réel** avec ses dates réelles de début et de fin, chacune précédée d'un point de la couleur de sa barre de Gantt. La ligne **Réel** n'apparaît que lorsque l'initiative a des dates réelles et que vous êtes autorisé à les voir. La colonne **CP** se trouve à droite, avant **Rapport**.

### Regroupement et filtrage

Utilisez la barre d'outils pour :

- **Regrouper par** tout type de fiche lié (p. ex., Organisation, Plateforme). Une initiative liée à plusieurs fiches de ce type — par exemple deux Applications — est listée dans chacun de leurs groupes et compte dans les totaux de chaque groupe ; la barre KPI ne la compte toujours qu'une seule fois
- **Regrouper par** un sous-type d'initiative (p. ex., Programme), proposé dans une seconde section du même menu, pour voir chaque programme avec toutes les initiatives situées en dessous (voir ci-dessous)
- **Filtrer par sous-type** (Idée, Programme, Projet, Épique)
- **Rechercher** par nom d'initiative
- **Afficher la hiérarchie** pour imbriquer les initiatives de chaque groupe sous leur initiative parente (voir ci-dessous)
- **Sous-grouper par sous-type** pour scinder chaque groupe par sous-type (voir ci-dessous)

Ces réglages sont conservés dans l'URL : l'actualisation de la page conserve donc votre vue actuelle, et un lien que vous partagez ouvre le même portefeuille. Le portefeuille mémorise aussi sa recherche, son regroupement, son sous-type, ses réglages de hiérarchie et ses filtres dans votre navigateur, et les restaure lorsque vous revenez — depuis le menu PML, ou avec la flèche de retour après avoir ouvert une initiative. Un lien qui porte ses propres réglages s'ouvre avec ceux-ci, et ils deviennent les réglages mémorisés. L'icône **Réinitialiser les paramètres par défaut** dans la barre de titre ramène le portefeuille à ses valeurs par défaut.

#### La section Filtres

Sous la barre d'outils se trouve une section **Filtres**, repliée la première fois que vous ouvrez le portefeuille pour qu'il reste visible, puis dans l'état où vous l'avez laissée ; tant qu'elle est repliée, une puce dans son en-tête indique combien de filtres sont actifs. Dépliez-la pour restreindre le portefeuille, avec les mêmes filtres que les rapports :

- **Fiches liées** — conserve les initiatives liées aux fiches que vous choisissez, par exemple une Organisation ou une Application. **Inclure les sous-fiches** conserve aussi les initiatives liées aux fiches situées sous une fiche choisie dans sa hiérarchie
- **Étiquettes** — conserve les initiatives portant les étiquettes que vous choisissez
- **Champs** — conserve les initiatives dont les propres champs (les attributs du type Initiative) correspondent aux valeurs que vous choisissez Les champs d'une section qu'un administrateur a marquée **Masqué des filtres** ne sont pas affichés, mais la pastille **Ajouter un filtre** au bout de la ligne les liste, avec une recherche par nom de champ ou de section ; un champ ajouté a un bouton **×** qui le retire avec ses valeurs. **Ajouter un filtre** propose aussi les champs texte, nombre et date — un code qui contient un texte, un budget entre deux montants, une plage de dates — et les champs de coût aux personnes autorisées à voir les coûts (voir [Ajouter des champs à filtrer](reports.md#add-filter))
- **Parties prenantes** — conserve les initiatives où un rôle de partie prenante est tenu par l'une des personnes que vous choisissez (une liste par rôle ; **(vide)** conserve les initiatives où personne ne tient le rôle). Il n'est affiché qu'aux personnes autorisées à voir qui est affecté à une fiche et lit les affectations du jour (voir [Filtrer par parties prenantes](reports.md#stakeholder-filter)). Un lien vers le portefeuille portant un filtre Parties prenantes montre toutes les initiatives à un lecteur sans cette permission : le filtre est ignoré pour lui

Les filtres actifs sont conservés dans l'URL et mémorisés avec le reste du portefeuille : un lien que vous partagez ouvre donc le même portefeuille, et ils sont listés dans la ligne de paramètres d'une impression ou d'un export. Les champs que vous avez ajoutés voyagent dans le lien et sont eux aussi mémorisés. **Tout effacer** vide les valeurs de la section Filtres, conserve les champs ajoutés et laisse le reste de la barre d'outils tel quel ; **Réinitialiser les paramètres par défaut** retire aussi les champs ajoutés.

#### Afficher la hiérarchie des initiatives

Lorsque certaines initiatives du portefeuille ont une initiative parente elle-même présente dans le portefeuille, la barre d'outils propose **Afficher la hiérarchie**. Une fois activée, chaque groupe présente ses initiatives sous forme d'arborescence : une initiative enfant apparaît en retrait sous son parent, le chevron placé devant le nom d'un parent replie ou déplie sa sous-arborescence, et chaque ligne affiche son sous-type, afin que le rôle de chaque niveau (par exemple Programme → Projet → Épique) reste visible. **Profondeur d’affichage** limite l'arborescence à ses premiers niveaux (*Niveau 1*, *Niveau 2*, … ou *Tous les niveaux*).

Le regroupement reste prioritaire : la hiérarchie s'imbrique **à l'intérieur de chaque groupe**, si bien qu'une initiative dont le parent appartient à un autre groupe apparaît comme ligne de premier niveau de son propre groupe. Les filtres s'appliquent d'abord et l'arborescence montre ce qui reste : lorsque la recherche ou le filtre de sous-type exclut un parent, ses enfants remontent au premier niveau, au lieu que le parent soit conservé comme contexte.

![Portefeuille PML avec la hiérarchie affichée](../assets/img/fr/101_ppm_portefeuille_hierarchie.png)

#### Sous-grouper par sous-type

**Sous-grouper par sous-type** divise chaque groupe en un sous-groupe par sous-type, dans l'ordre où les sous-types sont définis sur le type Initiative, les initiatives sans sous-type venant en dernier. Chaque sous-groupe a son propre en-tête, se replie séparément et porte sa propre ligne de totaux ; les totaux du groupe couvrent toujours toutes ses initiatives. Le commutateur n'est pas disponible tant que la hiérarchie est affichée, car l'arborescence couvre déjà tous les sous-types.

#### Regrouper par un sous-type d'initiative

Le menu **Grouper par** comporte deux sections : **Types de fiches liés** et **Sous-types d’initiative**, les sous-types définis sur le type Initiative. Choisir un sous-type — par exemple **Programme** — affiche un groupe par initiative de type Programme. Le programme donne son nom au groupe et n'en est **que l'en-tête, jamais une ligne** ; le groupe contient **toutes les initiatives situées en dessous, à toute profondeur** et quel que soit leur sous-type, si bien qu'un programme imbriqué sous un autre programme est une ligne du groupe du programme le plus haut.

La ligne de bas de groupe remplace la ligne de totaux : libellée du nom du sous-type, elle affiche le budget, le réel et les dates **propres** au programme ou — lorsqu'il n'en a pas — les montants **dérivés** des initiatives situées en dessous, dessinés en contour, en pointillés et en italique comme décrit sous *Agréger les montants sur les initiatives parentes*. Les initiatives sans programme au-dessus d'elles figurent sous **Non groupé**. Une initiative intermédiaire que vous ne pouvez pas voir, qui est archivée ou qu'un portail ne publie pas **rompt la chaîne** : ce qui se trouve en dessous n'est plus regroupé sous le programme au-dessus. **Afficher la hiérarchie** n'apparaît que lorsque quelque chose est imbriqué sous les enfants directs d'un programme, et le filtre de sous-type ne propose pas le sous-type de regroupement, car ses initiatives sont des en-têtes et non des lignes.

#### Agréger les montants sur les initiatives parentes

Chaque initiative affiche ses propres montants dès qu'elle en a : les barres CapEx et OpEx d'un parent couvrent les lignes de budget et de coût saisies sur le parent, et sa barre de Gantt ses propres dates de début et de fin. Un parent **sans ligne de budget propre** affiche à la place le budget des initiatives situées en dessous, et un parent **sans ligne de coût propre** leur réel ; dans les deux cas, la barre est dessinée **en contour** avec des montants en italique, et son infobulle indique quelle moitié vient d'en dessous. Un parent **sans date de début ni de fin** couvre la période allant du début le plus précoce à la fin la plus tardive des initiatives situées en dessous, sous forme de barre **en pointillés** aux trimestres en italique. Une infobulle indique chaque fois combien d'initiatives sont couvertes. Les trois règles sont indépendantes — un programme qui porte le budget pendant que ses projets saisissent les dépenses affiche son propre budget face à leur réel, et un programme peut porter ses propres dates et afficher malgré tout les coûts de ses projets — et il suffit d'une ligne de budget, d'une ligne de coût ou d'une date sur le parent pour que cette partie revienne à ses propres montants. Seules comptent les initiatives que vous pouvez voir et, sur un portail, celles que le portail publie. Les totaux de groupe et la barre d'indicateurs continuent d'additionner les seules lignes saisies, de sorte que chaque montant n'est compté qu'une fois.

Les montants dérivés n'existent que sur le tableau PML et sur les onglets **Vue d'ensemble** et **Budget et coûts** de l'initiative elle-même. Pour reporter un total agrégé dans l'inventaire, les rapports ou un portail, définissez un champ calculé qui ajoute le budget propre de chaque niveau aux totaux de ses enfants — voir [Agréger les montants PML le long de la hiérarchie des initiatives](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). Une modification PML sur un enfant relance les calculs de toutes les initiatives situées au-dessus de lui, de sorte que le total du parent évolue immédiatement.

### Impression et export

Le portefeuille propose les mêmes actions de barre de titre que les rapports :

- **Imprimer / Enregistrer en PDF** — l'icône d'imprimante imprime le portefeuille tel qu'il apparaît à l'écran. La barre d'onglets, la barre de filtres et les fenêtres contextuelles de survol sont masquées, le regroupement, le sous-type et la recherche actifs ainsi que les filtres de la section Filtres sont imprimés sous forme de ligne de paramètres compacte, et la grille chronologique n'est plus rognée : toutes les colonnes tiennent dans la page. Lorsque la hiérarchie ou le sous-groupement est activé, la ligne de paramètres l'indique également, avec la profondeur d’affichage.
- **Exporter vers PowerPoint (.pptx)** — depuis le menu **⋮**. La première diapositive porte le titre, l'horodatage de génération et les filtres actifs, accompagnés du portefeuille en qualité de présentation ; les portefeuilles longs se poursuivent sur d'autres diapositives, découpées uniquement entre initiatives — jamais au milieu d'une ligne, d'un en-tête de groupe ou d'une ligne de totaux.
- **Exporter vers Excel (.xlsx)** — également depuis le menu **⋮**. Une ligne par initiative avec son groupe, son sous-type, son chef de projet, ses dates de début et de fin, les trois indicateurs de santé, le CapEx / OpEx prévu et réel, et la date du dernier rapport d'avancement. Les lignes suivent l'ordre affiché à l'écran ; lorsque la hiérarchie est affichée, une colonne **Parent** indique l'initiative parente de chaque initiative. Trois colonnes, **Origine du budget**, **Origine des coûts** et **Origine des dates**, indiquent si le budget, le réel et les dates d'une ligne sont les siens ou le total des initiatives situées en dessous. Lorsque le tableau est regroupé par un sous-type d'initiative, l'initiative de regroupement est la **première ligne de son groupe**, avec les montants qu'affiche sa ligne de bas de groupe.

## Vue Détaillée de l'Initiative

Le **Début réel** et la **Fin réelle** sont des champs intégrés à la fiche Initiative. Vous pouvez modifier ou effacer leur valeur. Les administrateurs peuvent modifier leur libellé et leur emplacement dans le métamodèle. Les définitions sont protégées contre la suppression.

Cliquez sur n'importe quelle initiative pour ouvrir sa page de détail avec sept onglets :

### Onglet Vue d'Ensemble

![Vue d'ensemble de l'initiative PML](../assets/img/fr/41_ppm_vue_ensemble.png)

La vue d'ensemble montre un résumé de la santé et des finances de l'initiative, en une colonne dans cet ordre :

- **Description** — Affichée lorsque l'initiative en a une
- **Chronologie** — Dates prévisionnelles et réelles et deux pistes sur la même échelle trimestrielle, avec l'anneau **Achèvement** à côté des dates
- **Résumé de santé** — La date du rapport, les indicateurs de délai, de coût et de périmètre et trois textes (résumé, réalisations, prochaines étapes) du dernier rapport de statut, selon les permissions de visibilité. **Gérer** ouvre l'éditeur de rapport de statut pour un nouveau rapport
- **Gestion des risques** — Les risques actifs (ouverts et en cours d'atténuation) : des tuiles, un anneau par tranche de score dont vous cliquez sur la légende pour masquer ou afficher une tranche, un graphique par statut et une carte thermique compacte. **Gérer** ouvre la fenêtre **Gérer** sur son onglet **Risques**
- **Finances** — Budget vs. coût pour le total, CapEx et OpEx, avec l'écart (coût moins budget : vert sous le budget, ambre au-dessus) ; affichées aux lecteurs autorisés à voir les coûts

Les boutons **Gérer** nécessitent la permission de gestion PML et les droits de modification sur la fiche. La flèche de retour de la page, dans l'en-tête et sur un téléphone, ramène à l'onglet **Portefeuille**.

- **Montants venus d'en dessous** — Lorsque l'initiative n'a aucune ligne de budget propre, son budget total, ses barres de budget et l'écart affichent à la place le budget des initiatives situées en dessous : en italique, marqués d'une flèche ↳, avec la piste de budget en contour et une infobulle indiquant combien d'initiatives sont couvertes. Lorsqu'elle n'a aucune ligne de coût propre, son réel vient d'en dessous de la même façon, avec les barres de dépense en contour. Les deux côtés sont décidés séparément, et la saisie d'une première ligne propre fait revenir ce côté aux montants propres de l'initiative.
- **Sous cette initiative** — Lorsque l'initiative a des initiatives en dessous d'elle, une ligne sous les barres de budget indique leur nombre, leur budget et leurs dépenses réelles additionnés, ainsi que la période couverte par leurs dates. Elle s'affiche à côté des montants propres de l'initiative et ne s'y ajoute jamais. Lorsque le budget et le réel viennent déjà tous deux d'en dessous, la ligne ne garde que le nombre et la période couverte.

### Onglet Rapports de Statut

![Rapports de statut PML](../assets/img/fr/42_ppm_rapports_statut.png)

Les rapports de statut mensuels suivent la santé du projet au fil du temps. Chaque rapport comprend :

| Champ | Description |
|-------|-------------|
| **Date du rapport** | La date de la période de rapport |
| **Santé du calendrier** | En cours, À risque ou Hors piste |
| **Santé des coûts** | En cours, À risque ou Hors piste |
| **Santé du périmètre** | En cours, À risque ou Hors piste |
| **Résumé** | Résumé exécutif du statut actuel |
| **Réalisations** | Ce qui a été accompli pendant cette période |
| **Prochaines étapes** | Activités planifiées pour la prochaine période |

Chacun des trois textes est limité à 250 caractères. L'éditeur affiche un compteur et refuse davantage.

### Onglet Budget et Coûts

![Budget et coûts PML](../assets/img/fr/43_ppm_budget_couts.png)

Le **Budget prévisionnel** présente chaque ligne avec les colonnes **Exercice**, **Catégorie** (CapEx ou OpEx) et **Fournisseur**. Les tableaux défilent latéralement lorsqu'ils sont plus larges que la page. Développez une ligne pour voir ses **Postes de coût**, puis un poste pour consulter le **Facturé réel**. Le début de l'exercice est défini dans les [paramètres](../admin/settings.md#fiscal-year-start).

Saisissez les montants du budget, des coûts, de l'ERP et des factures hors TVA. Un poste de coût comporte un montant Prévu, un montant Réel et un montant ERP, chacun dans sa propre colonne. Le facturé réel sert à enregistrer les factures déjà émises.

- Les tableaux de budget, de postes de coût et de factures n'offrent que la création, la modification et la suppression.
- Ajoutez un poste depuis sa ligne budgétaire. Les anciennes lignes sans budget sont listées sous **Coûts sans budget**.
- Indiquez la date, la référence et le montant de la facture. Si une facture couvre plusieurs postes, enregistrez la part correspondante sous chacun.
- Un poste affiche le coût réel, le montant facturé et le reste à facturer. Le reste correspond au coût réel moins le facturé et peut être négatif. Le budget additionne les postes rattachés, avec des sous-totaux par exercice et catégorie.
- Le budget, les coûts réels et les graphiques utilisent les montants du budget et des postes de coût. Enregistrer une facture ne change que les montants facturés.

Si un fournisseur est configuré sur la ligne budgétaire, il apparaît dans la colonne **Fournisseur** et les postes en héritent et peuvent choisir un fournisseur enfant direct autorisé. Le champ n'est pas répété parmi les champs supplémentaires. Consultez la [configuration des budgets et coûts](../admin/settings.md#pml-budget-costs) pour les champs supplémentaires et calculés.

Si l'initiative n'a pas de budget ou de coûts propres, la valeur correspondante peut venir d'initiatives descendantes visibles. Les deux côtés sont indépendants. Les lignes dérivées affichent un tiret pour les coûts liés et la facturation. Les totaux actualisent automatiquement `costBudget`, `costActual` et `costErp` (**Coût ERP**) sur la fiche. En présence de postes de coût PML, ces champs sont en lecture seule.

#### Totaux

Une bande en haut de l'onglet additionne les montants de l'initiative sur toute sa durée :

- **Budget total** et **Coût total** — les montants enregistrés dans Budget prévisionnel et Postes de coût. Cliquez sur **Budget total** pour voir le budget, le coût et l'écart répartis par **CapEx** et **OpEx**.
- **Écart** — coût moins budget, avec son pourcentage du budget. Il est vert tant que le coût est inférieur au budget, et ambre au-delà. La vue d'ensemble et le rapport d'initiative affichent le même chiffre.
- **Total facturé** et **Reste à facturer** — ce qui a été facturé, et le coût encore non facturé, chacun en pourcentage du coût total. Ils comptent chaque poste de coût, y compris les coûts sans budget ; ils peuvent donc dépasser le pied du Budget prévisionnel.

Une seconde ligne donne une **estimation de la valeur acquise**, calculée à partir de l'achèvement de l'initiative (ses lots de travail) et des totaux ci-dessus. Chaque tuile porte un **(i)** avec la formule et un exemple chiffré tiré des données de l'initiative :

- **VA** (valeur acquise) = Achèvement × Budget
- **CPI** (performance de coût) = VA ÷ Coût. En dessous de 1, les dépenses sont en avance sur le travail réalisé ; au-dessus de 1, elles sont en retard.
- **EAC** (estimation à terminaison) = Budget ÷ CPI
- **Écart à terminaison** = EAC − Budget. Positif signifie un dépassement attendu (ambre), négatif une économie attendue (vert). Il a le même signe que l'Écart ; la gestion classique de la valeur acquise l'écrit dans l'autre sens.

Ce sont des estimations : l'achèvement n'est pas une valeur comptable, et elles utilisent les totaux sur toute la durée, elles ne suivent donc pas l'exercice. Sans lots de travail, sans coût ou sans budget, les tuiles affichent **n.d.**.

#### Coût par Fournisseur

Sous la bande, trois graphiques montrent où va l'argent :

- **Où va le coût, par Fournisseur parent** — un anneau des coûts totaux par Fournisseur de la ligne budgétaire. Les six plus importants ont leur propre segment, le reste est regroupé sous **Autres** ; le centre affiche le total des segments visibles.
- **Quels Fournisseurs reçoivent l'argent** — barres des coûts totaux par Fournisseur de chaque poste de coût (le Fournisseur enfant lorsqu'il est choisi), colorées comme leur Fournisseur parent dans l'anneau. Les dix plus importants ont leur propre barre.
- **Facturons-nous au rythme des dépenses ?** — une barre **Coût** et une barre **Facturé**, chacune empilée par Fournisseur, face à une ligne en pointillés au niveau du budget total. Une facture compte pour le Fournisseur de son poste de coût.

Cliquez sur une entrée de légende pour masquer ou afficher ce Fournisseur ; les totaux suivent ce qui est affiché. Un coût sans Fournisseur est affiché comme **Non précisé**, et un Fournisseur que vous n'êtes pas autorisé à voir comme **Fournisseur non visible**, sans son nom, afin que les graphiques restent égaux au coût total. Un Fournisseur dont le coût net est nul ou négatif (par exemple après un avoir) est listé sous le graphique plutôt que tracé. Lorsqu'aucun Fournisseur n'est configuré pour les budgets, les deux premiers graphiques sont remplacés par une note.

Lorsque l'initiative n'a pas de postes de coût propres et que son coût provient des initiatives qui lui sont subordonnées, le Total facturé et les trois graphiques utilisent aussi leurs factures et leurs Fournisseurs.

La bande et les graphiques apparaissent aussi dans la fenêtre **Gérer** que la page de la fiche ouvre sur les coûts.

### Onglet Gestion des Risques

![Gestion des risques PML](../assets/img/fr/44_ppm_gestion_risques.png)

Le registre des risques suit les risques de l'initiative. Chaque risque comporte :

| Champ | Description |
|-------|-------------|
| **Titre** | Brève description du risque |
| **Description** | Le risque dans son intégralité |
| **Probabilité** | Score de probabilité (1–5) |
| **Impact** | Score d'impact (1–5) |
| **Score de risque** | Calculé automatiquement comme probabilité × impact |
| **Statut** | Ouvert, En atténuation, Atténué, Fermé ou Accepté |
| **Atténuation** | Actions d'atténuation planifiées |
| **Responsable** | Utilisateur responsable de la gestion du risque |

Un bandeau de synthèse au-dessus de la grille affiche le **Total des risques**, le nombre de risques au statut **Ouvert** et les **Risques élevés**.

#### La grille des risques

Les risques sont listés dans une grille construite comme l'[Inventaire](inventory.md) et le [Registre des risques](risks.md#grille-du-registre). Le texte n'est jamais tronqué : chaque ligne affiche le titre du risque en gras avec sa **description complète** en dessous, ainsi que l'**atténuation complète**, sur autant de lignes que nécessaire. Les adresses web de la description et de l'atténuation sont cliquables.

| Colonne | Affiche |
|---------|---------|
| **Risque** | Le titre, avec la description en dessous |
| **Score de risque** | Le score sous forme de puce colorée, avec *probabilité × impact* à côté (par exemple **20** *4 × 5*) |
| **Statut** | La puce de statut |
| **Responsable** | Le responsable du risque, ou un tiret |
| **Atténuation** | L'atténuation planifiée, ou un tiret |
| *(boutons)* | **Modifier** et **Supprimer** |

**Probabilité** et **Impact** sont aussi disponibles en colonnes distinctes ; elles sont masquées par défaut — activez-les dans l'onglet **Colonnes** du panneau de filtres.

- **Trier** — cliquez sur un en-tête de colonne. Tant que vous n'avez pas choisi votre propre tri, le score le plus élevé apparaît en premier.
- **Filtrer une colonne** — utilisez les filtres des en-têtes, comme sur les autres grilles.
- **Figer une colonne** — cliquez sur l'épingle de son en-tête pour la maintenir sur le bord gauche lors du défilement horizontal ; cliquez à nouveau pour la libérer.
- **Réorganiser les colonnes** — faites glisser un en-tête de colonne.
- **Redimensionner une colonne** — faites glisser le bord droit d'un en-tête, ou double-cliquez dessus pour l'ajuster au contenu ; **Réinitialiser** → **Réinitialiser les largeurs** dans l'onglet **Colonnes** ramène chaque colonne à sa largeur par défaut. Une cellule dont le texte est tronqué l'affiche en entier au survol ; les colonnes **Risque**, **Responsable** et **Atténuation** passent à la ligne à la place.
- **Menu de cellule** — faites un clic droit sur une cellule (appui long sur un appareil tactile) pour ouvrir le même menu contextuel que sur les autres grilles.

#### Panneau de filtres

Le panneau de gauche comporte deux onglets :

- **Filtres**
    - **Rechercher** — porte sur le titre, la description, l'atténuation et le responsable.
    - **Statut** — cochez une ou plusieurs puces de statut.
    - **Score de risque** — les tranches de score **Élevé** (15 ou plus), **Moyen** (6 à 14) et **Faible** (moins de 6).
    - **Responsable** — les responsables présents dans la liste, plus **Aucun responsable**.
    - **Effacer tous les filtres** réinitialise tous les filtres d'un coup.
- **Colonnes** — la liste **Ordre des colonnes** (faites glisser une ligne pour déplacer une colonne, utilisez son épingle pour la figer, **Réinitialiser l'ordre** pour rétablir l'ordre par défaut) et la liste **Colonnes visibles** pour afficher ou masquer des colonnes, avec **Tout sélectionner** pour afficher toutes les colonnes. La colonne Risque et les boutons sont toujours affichés. Dès que les colonnes visibles diffèrent de celles par défaut, **Réinitialiser** y revient : toutes les colonnes sauf Probabilité et Impact.

Le panneau se replie en un rail étroit, qui indique combien de filtres sont actifs, et son bord peut être déplacé pour le redimensionner. Sur un téléphone, le panneau est un tiroir, ouvert avec le bouton de filtre de la barre d'outils.

#### Barre d'outils

La barre d'outils indique combien de risques sont listés et propose :

- **Grouper par** — regroupe les lignes par **Statut**, **Responsable** ou **Tranche de score**.
- **Exporter** — télécharge les risques actuellement affichés au format `.xlsx` (voir ci-dessous).
- **Importer** — charge des risques depuis un `.xlsx` (voir ci-dessous).
- **Ajouter un risque** — ouvre la boîte de dialogue pour enregistrer un nouveau risque.

Le tri, les colonnes figées, l'ordre des colonnes, la largeur des colonnes, les colonnes visibles, la largeur du panneau et le regroupement sont mémorisés dans votre navigateur.

#### Exporter les risques vers Excel

**Exporter** télécharge les risques que la grille affiche actuellement — après les filtres du panneau, dans l'ordre de la grille — sous forme de `.xlsx` avec une ligne par risque et les colonnes **ID du risque**, **Titre du risque**, **Description**, **Probabilité**, **Impact**, **Score de risque**, **Statut**, **Responsable** et **Atténuation**. Le fichier est aussi un fichier d'import valide : exportez, modifiez dans Excel, puis réimportez-le.

#### Importer des risques depuis Excel {: #importing-risks }

**Importer** charge un `.xlsx` pour ajouter ou mettre à jour les risques de l'initiative. **Télécharger le modèle**, dans la boîte de dialogue, fournit un classeur avec les bons en-têtes et une ligne d'exemple.

- Une ligne portant un **ID du risque** issu d'un export **met à jour** ce risque, et uniquement les champs modifiés.
- Une ligne **sans ID du risque** **crée** un nouveau risque.
- Un ID du risque que l'initiative ne possède pas, ou utilisé deux fois dans le fichier, entraîne le **rejet** de la ligne.
- Les risques absents du fichier ne sont pas touchés : **l'import ne supprime jamais rien**.

Avant toute écriture, un aperçu classe chaque ligne comme **Nouveau**, **Mise à jour** (avec les champs qui changent), **Inchangé** ou **Rejeté** (avec la raison), et compte les avertissements. Les lignes rejetées sont ignorées ; le bouton importe les autres modifications. Un résultat indique ensuite combien de risques ont été créés, mis à jour ou sont en échec.

| Colonne | Règle |
|---------|-------|
| **Titre du risque** | Obligatoire |
| **Probabilité**, **Impact** | Un nombre entier de 1 à 5. Vide signifie 3 sur une nouvelle ligne et laisse la valeur inchangée lors d'une mise à jour |
| **Statut** | Ouvert, En atténuation, Atténué, Fermé ou Accepté. Vide signifie Ouvert sur une nouvelle ligne et laisse le statut inchangé lors d'une mise à jour |
| **Responsable** | Identifié par e-mail, puis par nom. Un responsable qui ne correspond à personne, ou à plusieurs personnes, donne un avertissement : la ligne est tout de même importée et le responsable reste inchangé |
| **Description**, **Atténuation**, **Responsable** | Une cellule vide efface le champ lors d'une mise à jour |
| **Score de risque**, toute autre colonne | Ignorée — le score est toujours calculé |

Les colonnes sont reconnues par leur en-tête dans votre langue ou en anglais. Une colonne absente du fichier reste inchangée sur chaque risque mis à jour.

### Onglet Tâches

![Tableau de tâches PML](../assets/img/fr/45_ppm_tableau_taches.png)

Le gestionnaire de tâches prend en charge les vues **tableau Kanban** et **liste** avec quatre colonnes de statut :

- **À faire** — Tâches pas encore commencées
- **En cours** — Tâches en cours de réalisation
- **Terminé** — Tâches terminées
- **Bloqué** — Tâches qui ne peuvent pas progresser

Les tâches peuvent être filtrées et regroupées par élément de Structure de Découpage du Travail (WBS). En mode regroupé, chaque lot de travaux apparaît comme un groupe — y compris un lot qui ne contient encore aucune tâche, qui affiche une indication et un bouton **Ajouter une tâche** ouvrant la boîte de dialogue de tâche avec ce lot présélectionné. Les jalons n'apparaissent qu'une fois qu'ils contiennent une tâche. Glissez-déposez les tâches entre les colonnes pour mettre à jour le statut. Chaque tâche prend en charge :

- Une description, dont le champ dans la boîte de dialogue de la tâche s'agrandit au fil de la saisie — jusqu'à 16 lignes, puis il défile
- Niveaux de priorité (Critique, Haute, Moyenne, Faible)
- Responsable (avec notification lors de l'assignation)
- Dates de début et d'échéance
- Tags pour la catégorisation
- Commentaires pour la discussion
- Une **référence externe** (voir ci-dessous)

#### Référence externe {: #external-reference }

Les équipes gardent souvent ici la structure du projet et l'exécution détaillée dans un autre outil — Jira, Microsoft Planner, Azure DevOps ou similaire. Une tâche ou un lot de travaux peut pointer vers l'élément qui le suit là-bas : dans sa boîte de dialogue, renseignez **Lien externe** avec l'adresse web de l'élément (elle doit commencer par `http://` ou `https://`) et, facultativement, **Nom affiché** avec un court libellé tel que `PROJ-123`. Un nom affiché nécessite un lien ; pour supprimer la référence, videz les deux champs (vider le lien seul efface aussi le nom). Tant que le lien est valide, le bouton à la fin du champ l'ouvre dans un nouvel onglet.

La référence s'affiche sous forme de lien qui s'ouvre dans un nouvel onglet : sur la fiche d'une tâche dans le tableau et dans la colonne **Référence** du [diagramme de Gantt](#gantt-tab) — le nom affiché s'il y en a un, sinon une icône de lien (survolez-la pour voir l'adresse). Un clic ouvre l'élément sans ouvrir la tâche.

Le lien ouvre l’élément externe dans un nouvel onglet. Turbo EA ne lit ni ne modifie cet élément. Le lien ne figure ni dans le [rapport d’initiative](#initiative-report) imprimé ni sur les portails web.

Les filtres d'affichage (mode de vue, filtre WBS, bascule de regroupement) sont conservés dans l'URL entre les actualisations de page.

### Onglet Gantt {: #gantt-tab }

![Diagramme de Gantt PML](../assets/img/fr/46_ppm_gantt.png)

Le diagramme de Gantt visualise le calendrier du projet avec :

- **Lots de travaux (WBS)** — Éléments hiérarchiques de structure de découpage du travail avec dates de début/fin
- **Tâches** — Barres de tâches individuelles liées aux lots de travaux
- **Jalons** — Dates clés marquées par des indicateurs en losange
- **Barres de progression** — Pourcentage d'achèvement visuel. Une tâche n'a pas de pourcentage propre : son remplissage suit son statut — **À faire (0%)**, **En cours (50%)**, **Terminé (100%)**. Cliquez sur la pastille de pourcentage d'une tâche pour ouvrir un curseur dont les trois crans portent le nom de ces statuts ; choisir un cran change le statut, et faire glisser le remplissage sur la barre de la tâche fait de même. Un lot de travaux feuille dispose d'un curseur libre par pas de 5%. Les lots de travaux qui ont des lots de travaux enfants **ou des tâches** affichent une pastille en lecture seule dont la valeur est calculée automatiquement à partir du sous-arbre.
- **Repères trimestriels** — Grille de chronologie pour l'orientation

Interagir avec le diagramme de Gantt :

- **Cliquez sur un en-tête de colonne** (Titre, %, Responsable, Date de début, Date de fin ou Référence) pour trier la liste selon cette colonne : croissant au premier clic, décroissant au deuxième, puis retour à l'ordre prévu au troisième. Une flèche à côté de l'en-tête indique le tri actif. Les éléments sont triés parmi leurs frères, de sorte qu'un lot de travaux ou une tâche imbriqué reste sous son parent. Les éléments sans responsable, sans date propre ou sans référence externe passent en dernier dans les deux sens, et la ligne **+** reste en bas. La Référence se trie selon ce que la colonne affiche : le nom affiché, ou l'adresse s'il n'y en a pas. Le choix est mémorisé dans votre navigateur. Sur téléphone, où seuls Titre et % sont affichés, seules ces deux colonnes peuvent être triées
- **Cliquez sur un lien dans la colonne Référence** pour ouvrir la [référence externe](#external-reference) du lot de travaux ou de la tâche dans un nouvel onglet. Le clic n'ouvre ni la boîte de dialogue de l'élément ni un glissement. La colonne n'est pas affichée sur téléphone
- **Faites glisser une ligne de la liste des tâches** pour la réorganiser : déposez-la au-dessus ou en dessous d'une autre ligne pour la placer à cet endroit, ou sur un lot de travaux pour la déplacer à l'intérieur, à la fin. Déposée juste en dessous d'un lot de travaux ouvert, elle devient le premier élément de ce lot ; déposée sur une tâche, elle se place juste après cette tâche. Les lots de travaux restent toujours au-dessus des tâches qui partagent leur parent ; une tâche déposée à côté d'un lot de travaux passe donc en tête des tâches de ce parent. Un jalon ne peut pas contenir d'autres éléments. Tant que la liste est triée par un en-tête de colonne, supprimez d'abord le tri.
- **Sélecteur d'échelle** — Choisissez entre Jour, Semaine, Mois, Trimestre et Année ; le choix est mémorisé dans votre navigateur
- **Boutons +/− de zoom** — Naviguez d'un cran à la fois dans la même série de cinq échelles
- **Points aux extrémités des barres** — Glissez du point droit d'une barre vers le point gauche d'une autre pour créer une dépendance « finish-to-start ». Fonctionne entre lots de travaux et tâches dans toutes les combinaisons. Les cycles sont rejetés automatiquement. **Double-cliquez sur une flèche** pour la supprimer.
- **La ligne +** en bas de la liste demande quoi créer — un lot de travaux, un jalon ou une tâche — de sorte qu'une tâche saisie là atterrit dans l'onglet Tâches.

### Onglet Détails de la fiche

Le dernier onglet affiche la vue complète des détails de la fiche, y compris toutes les sections standard.

Dans **Coûts et calendrier**, la **Chronologie** vient en premier, avec l'**Achèvement** à côté des dates prévisionnelles et réelles autorisées. **Budget** et **Coût réel** sont côte à côte avec une barre **Budget total**, pour les lecteurs autorisés à voir les coûts. Le **Résumé de santé** et la **Gestion des risques** suivent, comme sur l'onglet Vue d'ensemble. Voir [Résumé de l'initiative](card-details.md#initiative-summary-initiative-cards).

### Rapport d'initiative {: #initiative-report }

![Rapport d'initiative PML](../assets/img/fr/103_ppm_rapport_initiative.png)

L'impression contient les dates prévisionnelles et réelles visibles, la hiérarchie déployée et les sous-totaux par exercice. Le facturé total de l'initiative est affiché selon les droits.

Le bouton **Rapport** dans l'en-tête de l'initiative, à côté de la puce du sous-type (une icône sur un téléphone), ouvre le **Rapport d'initiative** : une page en lecture seule qui rassemble ce que montrent les onglets, mise en page comme les autres rapports, avec le nom de l'initiative pour titre et une flèche de retour pour revenir à l'initiative. Les puces **Sections** de la barre d'outils affichent ou masquent chaque section ; toutes sont affichées la première fois, et votre choix est mémorisé dans votre navigateur :

| Section | Ce qui est affiché |
|---------|--------------------|
| **Vue d'ensemble** | Des tuiles pour **Budget total**, **Coût total**, **Écart** (coût moins budget) et **Achèvement** ; le **Résumé de santé** avec les trois indicateurs du dernier rapport de statut, en couleur et en toutes lettres, sa date de rapport et ses textes ; les barres **Finances** pour le total, CapEx et OpEx ; l'encadré **Chronologie** avec les dates prévisionnelles et réelles visibles, le sous-type et le statut d'initiative ; et la description. Les montants issus des initiatives sous-jacentes sont signalés, avec une note qui les explique |
| **Rapports de statut** | Le dernier rapport en entier, avec ses indicateurs, puis les rapports précédents dans un tableau avec la date, l'auteur et les indicateurs de santé |
| **Budget et coûts** | La même bande de totaux que l'onglet (Budget total, Coût total, Écart, Total facturé, Reste à facturer et l'estimation de la valeur acquise), avec le tableau CapEx / OpEx dessous, et les trois graphiques **Coût par Fournisseur** avec toutes les entrées de légende affichées ; puis la hiérarchie développée **Budget prévisionnel → Postes de coût → Facturé réel**, avec sous-totaux par exercice |
| **Gestion des risques** | Des tuiles pour **Total des risques**, **Ouvert** et **Risques élevés** ; la **Carte thermique des risques** croisant probabilité et impact, chaque cellule colorée selon la tranche de score et indiquant combien de risques elle contient, à côté d'un décompte **Par statut** ; puis chaque risque avec son score (et probabilité × impact), son statut, son responsable, sa description complète et son atténuation complète, le score le plus élevé en premier |
| **Tâches et planning** | Un tableau des lots de travail, chacun avec ses tâches en dessous, puis les tâches sans lot de travail, à côté d'une frise chronologique sur une échelle trimestrielle : une barre pour chaque lot de travail, remplie selon son achèvement, une barre pour chaque tâche dans la couleur de son statut, un losange pour un jalon (comme sur le diagramme de Gantt), un point pour un élément n'ayant qu'une seule date, et une ligne pour aujourd'hui lorsqu'il se trouve dans la période. Chaque ligne indique aussi son avancement ou son statut et sa priorité, et une légende explique les repères |

Pour imprimer le rapport ou l'enregistrer en PDF, utilisez le bouton **Imprimer / Enregistrer en PDF** de la barre de titre, comme pour tout rapport ; il ouvre la boîte de dialogue d'impression du navigateur, ou la feuille d'impression de Safari sur un iPhone ou un iPad, où vous pouvez aussi enregistrer en PDF. La page s'imprime en paysage, sans la barre d'outils ni la navigation de l'application, avec ses graphiques au format d'impression, et une ligne sous le titre indique le sous-type, le statut d'initiative, les dates de début et de fin et le moment où le rapport a été imprimé. Une section dans laquelle rien n'a été enregistré l'indique.

Pour reprendre le rapport dans une présentation, choisissez **Exporter vers PowerPoint (.pptx)** dans le menu **⋮** de la barre de titre. Le diaporama s'ouvre sur une diapositive de titre indiquant le nom de l'initiative, sa date de génération, ainsi que son sous-type, son statut et ses dates de début et de fin. Chaque section affichée sur la page suit sur sa propre diapositive, titrée du nom de la section, sous forme d'image de la section telle que vous la voyez ; une section longue se poursuit sur d'autres diapositives (« Budget et coûts — Page 2 / 3 »), et un tableau qui continue répète sa ligne d'en-tête. Le diaporama suit les puces **Sections** : une section que vous avez masquée, ou dans laquelle rien n'a été enregistré, est omise. Pendant la création du diaporama, le bouton du menu affiche un indicateur de chargement ; si l'export échoue, un message l'indique et vous pouvez réessayer.

Pour diffuser un **rapport de risques**, affichez uniquement **Gestion des risques**.

## Structure de Découpage du Travail (WBS)

La WBS fournit une décomposition hiérarchique du périmètre du projet :

- **Lots de travaux** — Regroupements logiques de tâches avec dates de début/fin et suivi de l'achèvement
- **Jalons** — Événements significatifs ou points d'achèvement
- **Hiérarchie** — Relations parent-enfant entre les éléments WBS
- **Référence externe** — Un lien facultatif vers l'élément qui suit le lot de travaux dans un autre outil comme Jira ou Planner, avec un nom affiché facultatif ; défini dans la boîte de dialogue du lot de travaux et affiché dans la colonne Référence du Gantt. Simple lien, jamais synchronisé ; voir [Référence externe](#external-reference)
- **Auto-achèvement** — L'achèvement est calculé automatiquement à partir des tâches du sous-arbre d'un lot de travaux : chaque tâche compte pour 0% (À faire, Bloqué), 50% (En cours) ou 100% (Terminé), pondérée par sa durée en jours (un jour lorsqu'une date manque), puis cumulé récursivement jusqu'aux éléments parents. Un lot de travaux sans aucune tâche en dessous conserve la valeur saisie à la main. La moyenne des lots de travaux de premier niveau est la progression globale de l'initiative — le chiffre de l'onglet Vue d'ensemble, et la variable `ppm.completion` qu'un [champ calculé](../admin/calculations.md#ppm-data-on-initiative-cards) peut afficher sur la fiche et dans un portail

## Intégration avec les détails de la fiche

Lorsque le PML est activé, les fiches **Initiative** affichent un onglet **PML** en dernière position dans la [vue détaillée de la fiche](card-details.md). Cliquer sur cet onglet ouvre directement la vue détaillée PML de l'initiative (onglet Aperçu). Cela offre un point d'accès rapide depuis n'importe quelle fiche Initiative vers sa page de projet PML complète.

Inversement, l'onglet **Détails de la fiche** dans la vue détaillée PML de l'initiative affiche les sections standard sans l'onglet PML, évitant ainsi une navigation circulaire.

## Permissions

| Permission | Description |
|-----------|-------------|
| `ppm.view` | Voir le tableau de bord PML, le diagramme de Gantt et les rapports d'initiatives, et lire les fiches d'initiative. Accordé à tous les rôles par défaut |
| `ppm.manage` | Créer et gérer les rapports de statut, tâches, budgets, postes de coût, risques et éléments WBS, sur les initiatives où les permissions de fiche ci-dessous l'autorisent aussi. Accordé aux rôles Admin et PPM Manager |
| `reports.ppm_dashboard` | Voir le tableau de bord du portefeuille PML. Accordé à tous les rôles par défaut |

Deux niveaux s'appliquent. La permission applicative ouvre une fonction ; la permission de fiche dit sur quelles initiatives elle s'applique. Une fiche que vous ne pouvez pas lire n'existe pas pour vous.

- **Gérer** les rapports de statut, les risques, les tâches et le Gantt exige `ppm.manage` **et** des droits de modification sur la fiche (`inventory.edit` ou un rôle de partie prenante avec **card.edit**).
- Les coûts (lignes de budget, postes de coût, factures) s'écrivent avec `ppm.manage` **et** des droits de modification des coûts sur la fiche (`costs.edit` ou un rôle de partie prenante avec **card.edit_costs**), et les coûts doivent être consultables.
- Un utilisateur sans accès aux coûts (`costs.view`, ou un rôle de partie prenante avec **card.view_costs**) ne voit **aucun montant** sur l'initiative : les lignes, descriptions, années, fournisseurs et dates restent, tandis que les montants, totaux, sous-totaux, cumuls et valeurs personnalisées calculées ou numériques sont omis. L'onglet **Budget et coûts** est masqué, sans message, et le portefeuille n'affiche aucun chiffre. Le rapport Coût de réalisation ne liste que les initiatives dont vous pouvez voir les coûts.
- Les routes de factures répondent « introuvable » (404) à un utilisateur sans accès aux coûts.
- Modérer (modifier ou supprimer) les commentaires des autres exige des droits de modification sur la fiche.
- Les boutons Gérer de l'initiative suivent ces droits, et le bouton **Gérer** des coûts sur la page de la fiche exige `ppm.manage` et des droits de modification des coûts : un utilisateur qui ne fait que consulter les coûts ne le voit pas.

| Fonction | Permissions requises |
|---|---|
| Voir la fiche (données générales) | `card.view` |
| Voir les coûts de la fiche | `card.view` + `view_costs` |
| Voir PML sans les coûts (rapports de statut, risques, tâches, Gantt) | `card.view` + `ppm.view` |
| Voir les coûts PML (budget, postes de coût, factures, montants) | `card.view` + `view_costs` + `ppm.view` |
| Modifier les données de la fiche | `card.view` + `card.edit` |
| Modifier PML sans les coûts | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Modifier les coûts PML | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Produire le rapport de coûts | `ppm.view` ; ne liste que les fiches avec `card.view` + `view_costs` |
| Ouvrir les pages PML | `ppm.view` |

`view_costs` est `costs.view` ou **card.view_costs** ; `edit_costs` est `costs.edit` ou **card.edit_costs**. Pour les Applications et les Composants IT, les postes de coût annuels se modifient avec `card.view` + `view_costs` + `edit_costs`, sans permission PML.

Le rôle de partie prenante **Contrôleur de coûts** lit l'initiative ainsi que ses rapports de statut, risques et Gantt, et ne modifie que les coûts ; donnez à ses titulaires le rôle applicatif **PPM Manager**. Un Responsable ou un Chef de projet IT continue de gérer l'initiative et ses coûts. **Dans le budget** dans la chronologie protégée exige aussi la visibilité des coûts.
