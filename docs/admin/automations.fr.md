# Automatisations

Les **Automatisations** (**Admin > Automatisations**) permettent à un administrateur d'écrire des **règles** qui maintiennent l'inventaire en ordre sans que personne ait à y penser : *quand* quelque chose arrive à une fiche, *si* la fiche présente un certain aspect, *alors* on agit en conséquence.

![Automatisations : la liste des règles](../assets/img/fr/124_admin_automatisations.png)

## Ce qu'est une règle

Une règle concerne un type de fiche et comporte trois parties :

| Partie | Question à laquelle elle répond | Exemple |
|--------|--------------------------------|---------|
| **Quand** | Qu'est-ce qui déclenche la règle ? | Une application est mise à jour |
| **Si** | Quelles fiches sont concernées ? | Personne n'est responsable technique |
| **Alors** | Que doit-il se passer ? | Créer un risque et une tâche |

La page présente chaque règle sous forme de phrase en langage clair, pour que vous puissiez lire ce qu'elle fait sans l'ouvrir.

Exemples d'usages des règles :

- Créer une tâche pour la personne qui a créé une application sans capacité métier
- Créer un risque pour une application active sans responsable technique
- Rédiger une décision lorsqu'une application entre dans sa phase de retrait
- Étiqueter chaque fiche qui n'a pas été revue depuis un an

## Qui peut faire quoi

Trois permissions, définies dans **Admin > Utilisateurs et rôles** :

| Permission | Ce qu'elle autorise |
|------------|---------------------|
| `automations.view` | Voir les règles et la page **Activité** |
| `automations.manage` | Créer, modifier, tester, activer, exécuter et supprimer des règles ; modifier les paramètres |
| `automations.grant_roles` | Écrire des règles qui attribuent ou retirent un rôle de partie prenante |

Par défaut, seul le rôle **Admin** les détient.

!!! warning "Une règle peut modifier toute fiche qu'elle concerne"
    Une règle agit avec l'autorité du système, et non avec celle de la personne qui l'a écrite. Quiconque détient `automations.manage` peut donc écrire une règle qui modifie des fiches qu'il ne peut que lire, ou qu'il ne peut pas voir du tout. N'accordez cette permission qu'à des personnes à qui vous confiez l'ensemble de l'inventaire. `automations.grant_roles` est distincte, car un rôle de partie prenante donne à la personne qui le reçoit des permissions sur la fiche.

Une règle continue de s'exécuter lorsque son auteur perd la permission ou quitte l'organisation : la permission détermine qui peut écrire des règles, et non si une règle enregistrée s'exécute.

Une règle peut désigner une fiche précise, par exemple la fiche parente sous laquelle déplacer une fiche. Lorsque vous ouvrez une règle qui désigne une fiche que vous n'êtes pas autorisé à lire, l'éditeur affiche **Une fiche que vous ne pouvez pas voir** à sa place, sans le nom de la fiche. Vous pouvez la laisser telle quelle ou la remplacer par une fiche que vous pouvez lire.

La création, la modification, l'activation ou la désactivation et la suppression d'une règle sont consignées dans le [journal de sécurité et d'administration](audit-log.md). L'entrée d'une modification indique qui a changé quelle règle et quelle partie de celle-ci : le déclencheur, une condition, une action, l'ordre des actions ou une option. Elle ne liste pas les anciennes et les nouvelles valeurs.

## Créer une règle

1. Ouvrez **Admin > Automatisations** et cliquez sur **Nouvelle règle**
2. Donnez un nom à la règle
3. Remplissez les trois étapes : **Quand**, **Si**, **Alors**
4. Cliquez sur **Enregistrer**

Une nouvelle règle est enregistrée **en pause**. Elle ne fait rien tant que vous ne l'activez pas.

![Automatisations : une règle ouverte dans l'éditeur](../assets/img/fr/125_admin_automatisations_editeur.png)

À côté des étapes, **En clair** affiche la phrase que la règle représente, ainsi que la liste des points encore à corriger. Cliquez sur un élément de la liste pour aller à son champ. Une règle comportant un point à corriger peut être enregistrée, mais elle ne peut pas être activée.

### 1 · Quand

Choisissez le **type de fiche**, puis ce qui déclenche la règle :

| Elle démarre | Signification |
|--------------|---------------|
| **Quand la fiche est créée** | Une fiche de ce type est créée |
| **Quand la fiche est mise à jour** | Une fiche de ce type est modifiée. Vous pouvez restreindre le déclenchement à la modification de certains champs |
| **Quand la fiche est archivée** | Une fiche de ce type est archivée |
| **Quand la fiche est restaurée** | Une fiche archivée de ce type est restaurée |
| **Quand une relation est ajoutée** | Une relation du type de relation choisi est ajoutée à une fiche de ce type |
| **Quand une relation est retirée** | Une relation du type de relation choisi est retirée d'une fiche de ce type |
| **Quand une tâche est terminée** | Une tâche liée à une fiche de ce type est marquée comme faite |
| **Selon un planning** | À heures fixes : chaque heure, jour, semaine, mois ou trimestre |

Pour un planning, vous choisissez la fréquence et l'heure, et l'éditeur affiche la prochaine exécution dans votre fuseau horaire et en UTC. **Avancé** affiche l'expression sous-jacente à cinq champs pour les cas que le formulaire ne couvre pas. Les plannings s'exécutent en UTC.

Changer le type de fiche efface les conditions et les actions, car elles dépendent des champs du type. L'éditeur demande confirmation avant de le faire.

### 2 · Si

Les conditions déterminent les fiches concernées par la règle. Une règle sans condition concerne toutes les fiches du type.

- Chaque condition compare un élément de la fiche à une valeur : un champ, le cycle de vie, le sous-type, le statut d'approbation, la qualité des données, un rôle de partie prenante (*n'a personne*, *a quelqu'un*), une relation (*n'a aucune*, *a au moins*), des tags, la date de fin de vie, ou le temps écoulé depuis la dernière modification de la fiche.
- Les conditions sont combinées avec **Toutes ces conditions** ou **L'une de ces conditions**.
- **Ajouter un groupe** imbrique un second ensemble de conditions dans le premier, par exemple *toutes ces conditions : statut est Approuvé, et l'une de ces conditions : A ou B*. Les groupes s'imbriquent sur un seul niveau.

### 3 · Alors

Les actions s'exécutent dans l'ordre affiché ; utilisez les flèches pour les réordonner. Une règle peut en comporter jusqu'à 25.

| Action | Ce qu'elle fait |
|--------|-----------------|
| **Définir un champ** | Écrit une valeur dans l'un des champs de la fiche |
| **Vider un champ** | Vide un champ |
| **Définir une date de cycle de vie** | Définit la date d'une phase du cycle de vie |
| **Définir le sous-type** | Modifie le sous-type de la fiche |
| **Définir la fiche parente** | Déplace la fiche sous une autre fiche |
| **Définir le nom** | Renomme la fiche |
| **Définir la description** | Remplace la description |
| **Définir les tags** | Ajoute ou retire des tags |
| **Créer une fiche liée** | Crée une nouvelle fiche et la relie à celle-ci |
| **Lier une relation** | Relie la fiche à une fiche existante |
| **Archiver la fiche** | Archive la fiche |
| **Attribuer un rôle de partie prenante** | Donne à une personne un rôle sur la fiche (nécessite `automations.grant_roles`) |
| **Retirer un rôle de partie prenante** | Retire un rôle à une personne (nécessite `automations.grant_roles`) |
| **Créer une tâche** | Crée une tâche liée à la fiche, pour une personne que vous désignez ou pour quiconque détient un rôle |
| **Créer un risque** | Crée un risque dans le registre des risques, lié à la fiche |
| **Mettre à jour un risque** | Modifie le risque que cette règle a créé auparavant pour la même fiche |
| **Rédiger une décision** | Crée une décision d'architecture à l'état de brouillon. Une règle ne signe jamais une décision |
| **Notifier des personnes** | Envoie une notification aux personnes de votre choix (voir [Notifier des personnes](#notifier-des-personnes)) |
| **Arrêter** | Met fin à la règle ici pour cette fiche |

Les textes, comme le titre d'une tâche, peuvent contenir des marqueurs tels que `{{card.name}}`, remplacés par les valeurs de la fiche lorsque la règle agit. Un marqueur correspondant à un champ de coût reste vide, car le texte peut être lu par des personnes qui ne sont pas autorisées à voir les coûts.

Lorsqu'une action a besoin d'une personne, vous pouvez désigner un utilisateur ou viser quelqu'un que la fiche connaît déjà : le créateur de la fiche, la dernière personne qui l'a modifiée, ou les détenteurs d'un rôle de partie prenante. Si personne ne correspond, la **personne de repli** définie dans les paramètres prend sa place.

### Notifier des personnes

**Notifier des personnes** prend un ou plusieurs destinataires, un titre et un message. Un destinataire peut être un utilisateur que vous désignez ou une personne déjà liée à la fiche, comme les titulaires d’un rôle de partie prenante.

![Automatisations : l’action Notifier des personnes](../assets/img/fr/128_admin_automatisations_notifier.png)

Une règle ne submerge pas les personnes :

- Lorsqu’une règle agit sur de nombreuses fiches à la fois (une planification, la vérification nocturne, **Exécuter maintenant**), chaque personne reçoit **une** notification qui liste les fiches.
- Lorsqu’une règle réagit aux modifications au fil de l’eau, la première notification part immédiatement. Ce qui suit dans les minutes suivantes est retenu puis envoyé ensemble, sous la forme d’une seule **synthèse**. La durée se règle avec le paramètre **Regrouper les notifications pendant**. Un import qui modifie 300 fiches envoie donc une notification d’abord, puis une synthèse par période, jamais 300.

Une synthèse ouvre ses détails dans l’application : la règle et une puce par fiche. Elle utilise le **titre de la synthèse** de l’action ; ce titre peut contenir `{{rule.name}}`, `{{count}}` et `{{cards}}`.

Une personne n’est informée que des fiches qu’elle peut lire : une fiche qu’elle ne peut pas lire est exclue de la synthèse, et une notification ne concernant que de telles fiches n’est pas envoyée. Une synthèse déjà livrée quitte la liste de cette personne lorsqu’une de ses fiches est ensuite supprimée ou masquée pour elle. Une notification ne nomme jamais une autre fiche, c’est pourquoi les espaces réservés aux deux extrémités d’une relation ne sont pas proposés ici. Chaque personne décide, dans ses [préférences de notification](../guide/notifications.md#preferences-de-notification), si l’**Avis d’automatisation** atteint la cloche, sa boîte de réception ou aucune des deux ; l’e-mail est désactivé par défaut.

### Autres options

- **Agir une fois par fiche** — la règle agit une fois sur une fiche, puis la laisse tranquille jusqu'à ce que la fiche cesse de correspondre aux conditions. Si elle correspond à nouveau plus tard, la règle agit de nouveau. Cette option est activée par défaut et empêche une règle de créer la même tâche à chaque modification d'une fiche.
- **Revérifier chaque nuit** — pour les règles qui démarrent à la création ou à la mise à jour d'une fiche : chaque nuit à 03:00 UTC, la règle vérifie aussi toutes les fiches du type. Utilisez-la pour les conditions qui deviennent vraies avec le temps et non par une modification, comme *fin de vie dans moins de 90 jours*.
- **Description** — une note pour vos collègues sur la raison d'être de la règle.

## Modèles

L’onglet **Modèles** propose des règles prêtes à l’emploi, regroupées par objectif : gouvernance, cycle de vie, qualité des données et livraison. **Utiliser ce modèle** crée la règle, en pause, et l’ouvre dans l’éditeur pour que vous puissiez l’ajuster avant de l’activer. Les textes de ses tâches, risques et notifications sont rédigés dans votre langue.

![Automatisations : la page Modèles](../assets/img/fr/127_admin_automatisations_modeles.png)

Un modèle que cet espace de travail ne peut pas exécuter indique ce qui manque, par exemple un type de fiche, un champ ou un rôle de partie prenante supprimé.

## Test

Le **Test** montre ce que la règle *ferait*, sans rien écrire : d'abord les totaux (*mettrait à jour 3 fiches, créerait 2 risques*), puis fiche par fiche. Vous pouvez tester une règle avant de l'enregistrer.

Un test lancé par vous ne couvre que les fiches que vous pouvez lire. Il n’envoie aucune notification et ne retarde ni une exécution planifiée ni **Exécuter maintenant** de la même règle.

## Activer une règle

Utilisez le commutateur dans la liste, ou **Activer** dans l'éditeur. Turbo EA propose de **la tester d'abord** ; c'est le choix recommandé pour une nouvelle règle.

Ensuite, la règle s'exécute d'elle-même : lorsque son événement survient, ou à son heure planifiée. La désactiver la remet **en pause** ; ce qu'elle a déjà fait n'est pas annulé.

## Exécuter maintenant

**Exécuter maintenant** fait vérifier immédiatement à une règle toutes les fiches de son type. La règle doit être activée. Avant de démarrer, Turbo EA indique ce qu'elle fera et demande s'il faut **inclure les fiches sur lesquelles elle a déjà agi**.

Comme pour un test, une exécution que vous lancez ne couvre que les fiches que vous pouvez lire. Les exécutions planifiées et celles déclenchées par un événement couvrent toutes les fiches.

## Laisser agir à nouveau

**Laisser agir à nouveau** (dans le menu **⋮** de la règle) fait oublier à la règle les fiches sur lesquelles elle a déjà agi. Utilisez-le après avoir modifié ce que fait une règle, lorsque vous voulez appliquer la nouvelle version aux fiches que l'ancienne a déjà traitées.

## Activité

L'onglet **Activité** liste ce que les règles ont fait : quand, quelle règle, quelle fiche, ce qui a lancé l'exécution, le résultat et un résumé. Filtrez par règle, résultat ou fiche ; ouvrez une ligne pour le détail de chaque action.

![Automatisations : la page Activité](../assets/img/fr/126_admin_automatisations_activite.png)

Vous ne voyez que les exécutions sur les fiches que vous pouvez lire. Une exécution échouée indique la raison, et sa règle apparaît sous **Requiert votre attention** dans la liste des règles. Une synthèse apparaît sur une ligne à part (*Synthèse envoyée à 3 personnes pour 12 fiches*) ; elle est affichée aux personnes qui peuvent lire chaque fiche.

L’activité conserve les 90 derniers jours. Les lignes plus anciennes sont supprimées ; les modifications elles-mêmes restent dans l’**historique** de chaque fiche.

Une fiche sur laquelle des règles ont agi affiche une puce dans son en-tête, par exemple **3 exécutions d’automatisation**, colorée selon le dernier résultat. Elle ouvre l’activité filtrée sur cette fiche.

### Annuler ce qu'une règle a fait

Tout ce qu'une exécution a modifié est regroupé en une seule entrée du [journal d'audit](audit-log.md), nommée d'après la règle. Chaque ligne de l'Activité y renvoie. **Restaurer** sur cette entrée annule les modifications de l'exécution sur les fiches, les relations, les tags, les parties prenantes, les risques, les décisions et les tâches encore ouvertes.

Dans l'onglet **Historique** d'une fiche, une modification faite par une règle est affichée comme **Automatisation : _nom de la règle_**.

## Ce qui déclenche les règles, et ce qui ne le fait pas

Une règle réagit à une modification quel qu'en soit l'auteur : une personne dans l'application, un import Excel, un import de catalogue, la synchronisation ServiceNow, un assistant IA via le serveur MCP, ou un programme via l'API.

Les **modifications propres à une règle ne déclenchent jamais de règles**, ni la règle elle-même, ni une autre. C'est ce qui empêche les règles de se déclencher mutuellement en boucle. Si deux choses doivent se produire, placez les deux actions dans une même règle.

## Ce que déclenche la modification d'une règle

Une modification faite par une règle est une modification ordinaire de la fiche :

- les champs calculés qui en dépendent sont recalculés
- le score de qualité des données est mis à jour
- les personnes qui suivent la fiche sont averties, comme pour toute autre modification
- une fiche ouverte par quelqu'un est actualisée et indique que la modification a été faite par une automatisation
- une fiche approuvée devient **Défectueuse**, comme après toute modification

## Ce qu'une règle ne peut pas faire

- **Modifier une fiche d'organisation.** Les fiches d'organisation ne peuvent être modifiées que par un administrateur, et une règle n'est pas une personne. L'éditeur vous avertit lorsque vous choisissez Organisation comme type de fiche ; une exécution sur une telle fiche est consignée comme échouée.
- **Définir une date que gère le calendrier de projet.** Les dates d'initiative associées au calendrier PPM ne sont modifiées que depuis le plan de projet.
- **Signer, remplacer ou révoquer une décision.** Une règle ne fait que rédiger.
- **Rappeler une notification.** Restaurer une exécution ne retire pas les notifications déjà envoyées à cause d'elle.

## Paramètres

L'onglet **Paramètres** (nécessite `automations.manage`) :

| Paramètre | Signification | Par défaut |
|-----------|---------------|------------|
| **Personne de repli** | Qui reçoit une tâche, une notification, un rôle ou la responsabilité d'un risque lorsque la règle ne désigne personne | Aucune |
| **Fiches par analyse planifiée** | Une exécution planifiée lit au plus ce nombre de fiches d'un type avant de s'arrêter (100 à 20 000) | 2 000 |
| **Regrouper les notifications pendant (minutes)** | Minutes pendant lesquelles les notifications suivantes d’une même règle, adressées à la même personne, sont retenues et envoyées en une seule synthèse (0 à 1 440). Avec 0, chacune est envoyée immédiatement | 15 |

Les paramètres appartiennent à cette instance : un [transfert d'espace de travail](workspace-transfer.md) ne les transporte pas.

## Bon à savoir

- **Des événements peuvent être manqués.** Une règle réagit à une modification en quelques secondes, mais si le serveur redémarre à ce moment-là, l'événement est perdu. Activez **Revérifier chaque nuit** pour les règles qui ne doivent manquer aucune fiche.
- **Un seul processus backend.** Les automatisations conservent leur file d'événements et leurs tâches en cours dans la mémoire du backend. Elles sont conçues pour un déploiement avec un seul processus backend, comme les autres fonctions en direct de Turbo EA.
- **Un test long ou une exécution immédiate est oublié après un redémarrage.** La page indique alors qu'elle a perdu la trace de l'exécution ; rien n'est laissé à moitié fait qu'une nouvelle exécution ne reprendrait pas.
- **Les règles créées à partir des données de démonstration sont en pause.** Une instance de démonstration contient quelques exemples de règles ; aucune n'agit tant que vous ne l'activez pas.
