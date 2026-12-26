# Automatisations

**Automatisations** (**Admin > Automatisations**) permet à un administrateur d'écrire des **règles** qui maintiennent l'inventaire en ordre sans que personne ait à y penser : *quand* quelque chose arrive à une fiche, *si* la fiche présente certaines caractéristiques, *alors* on fait quelque chose à ce sujet.

![Automatisations : la liste des règles](../assets/img/fr/124_admin_automatisations.png)

## Ce qu'est une règle

Une règle porte sur un type de fiche ou sur [des enquêtes](#regles-sur-les-enquetes), et comporte trois parties :

| Partie | Question à laquelle elle répond | Exemple |
|--------|---------------------------------|---------|
| **Quand** | Qu'est-ce qui déclenche la règle ? | Une application est mise à jour |
| **Si** | Quelles fiches concerne-t-elle ? | Personne n'est responsable technique |
| **Alors** | Que doit-il se passer ? | Ouvrir un risque et créer une tâche |

La page présente chaque règle sous forme de phrase en langage clair, afin de lire ce qu'elle fait sans l'ouvrir.

Exemples d'utilisation des règles :

- Créer une tâche pour la personne qui a créé une application sans capacité métier
- Ouvrir un risque pour une application active sans responsable technique
- Rédiger une décision lorsqu'une application entre dans sa phase de retrait
- Étiqueter toutes les fiches qui n'ont pas été revues depuis un an
- Interroger les responsables des applications critiques dont la qualité des données est faible
- Relancer les personnes qui n'ont pas répondu à une enquête

## Qui peut faire quoi

Trois autorisations, définies dans **Admin > Utilisateurs & Rôles** :

| Autorisation | Ce qu'elle permet |
|--------------|-------------------|
| `automations.view` | Voir les règles et la page **Activité** |
| `automations.manage` | Créer, modifier, tester, activer, exécuter et supprimer des règles ; modifier les paramètres |
| `automations.grant_roles` | Écrire des règles qui attribuent ou retirent un rôle de partie prenante, en donnant aux personnes les autorisations sur les fiches de ce rôle (accès aux coûts inclus) |

Par défaut, seul le rôle **Admin** détient ces autorisations.

!!! warning "Une règle peut modifier toute fiche qu'elle concerne"
    Une règle agit avec l'autorité du système, et non avec celle de la personne qui l'a écrite. Quiconque détient `automations.manage` peut donc écrire une règle qui modifie des fiches qu'il ne peut que lire. N'accordez cette autorisation qu'aux personnes à qui vous confiez l'ensemble de l'inventaire. `automations.grant_roles` est distinct, car un rôle de partie prenante donne à la personne qui le reçoit des autorisations sur la fiche.

Deux limites s'appliquent à une personne qui détient `automations.manage` sans tout voir :

- **Fiches masquées.** Si votre rôle masque certaines fiches, vous pouvez lire les règles, les tester (sauf [les règles sur les enquêtes](#regles-sur-les-enquetes)), les désactiver et les supprimer, mais vous ne pouvez ni enregistrer une règle, ni en activer une, ni l'exécuter maintenant, ni la laisser agir à nouveau, ni modifier les paramètres : une règle s'applique à chaque fiche de son type, y compris celles que vous ne voyez pas.
- **Coûts.** Une condition portant sur un champ de coût exige l'autorisation de voir les coûts. Une action qui écrit dans un champ de coût exige en outre l'autorisation de modifier les coûts. Sans elles, vous pouvez lire une telle règle, la désactiver ou la supprimer, mais vous ne pouvez ni l'enregistrer, ni la tester, ni l'activer, ni l'exécuter.

Une règle continue de fonctionner lorsque son auteur perd l'autorisation ou quitte l'entreprise : l'autorisation détermine qui peut écrire des règles, et non si une règle enregistrée s'exécute. Il en va de même lorsque vous masquez ensuite des fiches à un rôle : les règles que ses membres ont enregistrées auparavant restent actives et s'appliquent à chaque fiche. Relisez ces règles lorsque vous restreignez un rôle.

Une règle peut désigner une fiche précise, par exemple le parent sous lequel déplacer une fiche. Lorsque vous ouvrez une règle qui désigne une fiche que vous n'êtes pas autorisé à lire, l'éditeur affiche **Une fiche que vous ne pouvez pas voir** à sa place, sans le nom de la fiche. Vous pouvez la laisser telle quelle ou la remplacer par une fiche que vous pouvez lire.

Une règle qui nomme une fiche ou une personne supprimée depuis le signale dans la liste des points à corriger et ne peut pas être activée tant que vous ne l'avez pas remplacée. Une fiche archivée et une personne désactivée comptent toujours comme présentes.

La création, la modification, l'activation ou la désactivation et la suppression d'une règle sont consignées dans le [journal de sécurité et d'administration](audit-log.md). L'entrée d'une modification indique qui a changé quelle règle et quelle partie de celle-ci : le déclencheur, une condition, une action, l'ordre des actions ou une option. Elle ne liste pas les anciennes et les nouvelles valeurs.

## Créer une règle

1. Ouvrez **Admin > Automatisations** et cliquez sur **Nouvelle règle**
2. Donnez un nom à la règle
3. Remplissez les trois étapes : **Quand**, **Si**, **Alors**
4. Cliquez sur **Enregistrer**

Une nouvelle règle est enregistrée **En pause**. Elle ne fait rien tant que vous ne l'activez pas.

![Automatisations : une règle ouverte dans l'éditeur](../assets/img/fr/125_admin_automatisations_editeur.png)

À côté des étapes, **En clair** affiche la phrase que la règle représente, ainsi que la liste des points encore à corriger. Cliquez sur un élément de la liste pour aller à son champ. Une règle qui comporte un point à corriger peut être enregistrée, mais pas activée.

### 1 · Quand

Sous **Concerne**, choisissez un type de fiche ou **Enquêtes** (voir [Règles sur les enquêtes](#regles-sur-les-enquetes)). Choisissez ensuite ce qui déclenche la règle :

| Elle démarre | Signification |
|--------------|---------------|
| **Lors de la création** | Une fiche de ce type est créée |
| **Lors de la mise à jour** | Une fiche de ce type est modifiée. Vous pouvez restreindre à la modification de certains champs |
| **Lors de l'archivage** | Une fiche de ce type est archivée |
| **Lors de la restauration** | Une fiche archivée de ce type est restaurée |
| **Lorsqu'une relation est ajoutée** | Une relation du type choisi est ajoutée à une fiche de ce type |
| **Lorsqu'une relation est retirée** | Une relation du type choisi est retirée d'une fiche de ce type |
| **Lorsqu'une tâche est terminée** | Une tâche liée à une fiche de ce type est marquée comme faite |
| **Selon un planning** | À heures fixes : chaque heure, jour, semaine, mois ou trimestre |

Pour un calendrier, vous choisissez la fréquence et l'heure, et l'éditeur affiche la prochaine exécution dans votre fuseau horaire et en UTC. **Avancé** affiche l'expression sous-jacente à cinq champs pour les cas que le formulaire ne couvre pas. Les calendriers s'exécutent en UTC.

Changer le type de fiche efface les conditions et les actions, car elles dépendent des champs du type. L'éditeur le demande avant de le faire.

### 2 · Si

Les conditions déterminent les fiches concernées par la règle. Une règle sans condition concerne chaque fiche du type.

- Chaque condition compare un élément de la fiche à une valeur : un champ, le cycle de vie, le sous-type, le statut d'approbation, la qualité des données, un rôle de partie prenante (*n'a personne*, *a quelqu'un*), une relation (*n'en a aucune*, *en a au moins une*), des étiquettes, la date de fin de vie ou le temps écoulé depuis la dernière modification de la fiche.
- Les conditions se combinent avec **Toutes ces conditions** ou **L'une de ces conditions**.
- **Ajouter un groupe** imbrique un second ensemble de conditions dans le premier, par exemple *toutes ces conditions : statut est Approuvé, et l'une de ces conditions : A ou B*. Les groupes ne peuvent être imbriqués que sur un niveau.

### 3 · Alors

Les actions s'exécutent dans l'ordre affiché ; utilisez les flèches pour les réordonner. Une règle peut comporter jusqu'à 25 actions.

| Action | Ce qu'elle fait |
|--------|-----------------|
| **Définir un champ** | Écrit une valeur dans l'un des champs de la fiche |
| **Vider un champ** | Vide un champ |
| **Définir une date de cycle de vie** | Définit la date d'une phase du cycle de vie |
| **Définir le sous-type** | Modifie le sous-type de la fiche |
| **Définir la fiche parente** | Déplace la fiche sous une autre fiche |
| **Définir le nom** | Renomme la fiche |
| **Mettre à jour la description** | Remplace la description |
| **Modifier les tags** | Ajoute ou retire des étiquettes |
| **Créer une fiche liée** | Crée une nouvelle fiche et la relie à celle-ci |
| **Ajouter une relation** | Relie la fiche à une fiche existante |
| **Archiver la fiche** | Archive la fiche |
| **Attribuer une personne** | Donne à une personne un rôle sur la fiche (nécessite `automations.grant_roles`) |
| **Retirer une personne** | Retire un rôle à une personne (nécessite `automations.grant_roles`) |
| **Créer une tâche** | Crée une tâche liée à la fiche, pour une personne désignée ou pour quiconque détient un rôle |
| **Créer un risque** | Crée un risque dans le registre des risques, lié à la fiche |
| **Mettre à jour un risque** | Modifie le risque que cette règle a ouvert précédemment pour la même fiche |
| **Rédiger une décision** | Crée une décision d'architecture à l'état de brouillon. Une règle ne signe jamais une décision |
| **Notifier des personnes** | Envoie une notification aux personnes que vous choisissez (voir [Notifier des personnes](#notifier-des-personnes)) |
| **Envoyer une enquête** | Demande aux titulaires de rôles de partie prenante de vérifier des champs des fiches concernées (voir [Envoyer une enquête](#envoyer-une-enquete)). Uniquement pour une règle qui s'exécute selon un calendrier |
| **Relancer les personnes** | Relance les personnes qui n'ont pas répondu à une enquête (voir [Règles sur les enquêtes](#regles-sur-les-enquetes)). Uniquement pour une règle sur les enquêtes |
| **Appeler un autre système (webhook)** | Envoie la fiche à une adresse d'un autre système en HTTPS (voir [Appeler un autre système](#appeler-un-autre-systeme)) |
| **Arrêter** | Met fin à la règle ici, pour cette fiche |

Les textes, comme le titre d'une tâche, peuvent contenir des espaces réservés, par exemple `{{card.name}}`, qui sont remplacés par les valeurs de la fiche lorsque la règle agit. Un espace réservé pour un champ de coût reste vide, car le texte peut être lu par des personnes qui ne sont pas autorisées à voir les coûts.

Lorsqu'une action a besoin d'une personne, vous pouvez désigner un utilisateur ou viser quelqu'un que la fiche connaît déjà : la personne qui a créé la fiche, celle qui l'a modifiée en dernier, ou les titulaires d'un rôle de partie prenante. Si personne ne correspond, la **Personne de repli** des paramètres prend leur place.

### Notifier des personnes

**Notifier des personnes** prend un ou plusieurs destinataires, un titre et un message. Un destinataire peut être un utilisateur que vous désignez ou quelqu'un que la fiche connaît déjà, comme les titulaires d'un rôle de partie prenante.

![Automatisations : l'action Notifier des personnes](../assets/img/fr/128_admin_automatisations_notifier.png)

Une règle n'inonde pas les personnes de notifications :

- Lorsqu'une règle s'exécute sur de nombreuses fiches à la fois (un calendrier, la vérification nocturne, **Exécuter maintenant**), chaque personne reçoit **une** notification qui liste les fiches.
- Lorsqu'une règle réagit aux modifications au fur et à mesure, la première notification part immédiatement. Ce qui suit dans les minutes suivantes est retenu et envoyé ensemble, sous forme d'un seul **récapitulatif**. La durée est fixée par le paramètre **Regrouper les notifications pendant (minutes)**. Un import qui modifie 300 fiches envoie donc d'abord une notification, puis un récapitulatif par période, jamais 300.

Un récapitulatif ouvre ses détails dans l'application : la règle et une puce par fiche. Le **Titre de la synthèse** de l'action est utilisé ; il peut contenir `{{rule.name}}`, `{{count}}` et `{{cards}}`.

Une personne n'est informée que des fiches qu'elle peut lire : une fiche qu'elle ne peut pas lire est omise du récapitulatif, et une notification portant uniquement sur de telles fiches n'est pas envoyée. Un récapitulatif déjà remis quitte la liste de cette personne lorsqu'une de ses fiches est ensuite supprimée ou masquée. Une notification ne nomme jamais une autre fiche ; les espaces réservés pour les deux extrémités d'une relation ne sont donc pas proposés ici. Chaque personne décide, dans ses [préférences de notification](../guide/notifications.md#preferences-de-notification), si l'**Avis d’automatisation** atteint la cloche, sa boîte de réception ou aucun des deux ; l'e-mail est désactivé par défaut.

### Envoyer une enquête

**Envoyer une enquête** permet à une règle d'envoyer une [enquête](surveys.md) au sujet des fiches qu'elle retient, par exemple chaque trimestre au sujet des applications qui ne sont pas entièrement documentées. L'action n'est proposée qu'à une règle qui s'exécute **Selon un planning**, et une règle ne peut la comporter qu'une seule fois. Une telle règle ne peut s'exécuter qu'au plus une fois par jour.

![Automatisations : l'action Envoyer une enquête](../assets/img/fr/129_admin_automatisations_enquete.png)

Vous renseignez :

- **Nom de l’enquête**, **Message** et **Description**. Ils peuvent utiliser le nom de la règle et la date du jour, mais aucune valeur de fiche ni aucun décompte, car le même texte est envoyé à tous.
- **Rôles à interroger** : les rôles de partie prenante dont les titulaires sont interrogés.
- **Champs à vérifier** : jusqu'à 20 champs du type de fiche, chacun défini sur **Confirmer** ou **Mettre à jour**. Les champs de coût ne sont pas proposés.

Une exécution envoie **une seule** enquête pour toutes ses fiches, jusqu'à 500. Chaque personne n'est interrogée que sur les fiches qu'elle peut ouvrir, et seulement si son compte est actif et n'a pas expiré. Chaque personne reçoit une seule notification, quel que soit le nombre de fiches sur lesquelles elle est interrogée. Une fiche pour laquelle personne n'est à interroger est omise. Lorsque personne ne peut être interrogé au sujet des fiches retenues, aucune enquête n'est envoyée ; avec **Agir une fois par fiche**, ces fiches sont considérées comme traitées et ne sont pas interrogées plus tard, jusqu'à ce qu'elles ne correspondent plus aux conditions ou que vous utilisiez **Laisser agir à nouveau**.

L'enquête est une enquête ordinaire, sans auteur : vous suivez les réponses, les appliquez et la clôturez dans **Admin > Enquêtes**. Une règle ne clôture jamais une enquête et n'applique jamais une réponse.

**Plus de 500 fiches.** Les fiches au-delà des 500 premières ne sont pas touchées : aucune action de la règle ne s'exécute sur elles, et elles attendent la prochaine exécution. Une règle dont l'option **Agir une fois par fiche** est désactivée rencontre les mêmes 500 premières à chaque fois ; resserrez donc ses conditions.

**Lorsque l'enquête ne peut pas être envoyée.** L'activité indique la raison. Avec **Agir une fois par fiche** activé, la prochaine exécution envoie l'enquête et ne répète aucune des autres actions de la règle. Une fiche qui ne correspond plus aux conditions à ce moment-là n'est pas interrogée. Une règle dont **Agir une fois par fiche** est désactivé relance toutes ses actions, comme à son habitude.

!!! warning "Ne laissez pas une règle d'enquête modifier le champ que lisent ses conditions"
    Si une autre action de la même règle a déjà fait sortir une fiche des conditions propres à la règle (par exemple en remplissant le champ que la condition attend vide), et que l'enquête échoue ensuite à être envoyée, cette fiche n'est **pas** interrogée. Vous pouvez tout de même envoyer une enquête à la main.

**Annuler** l'exécution dans le [journal d'audit](audit-log.md) clôture l'enquête et retire les demandes auxquelles personne n'a encore répondu. Les réponses déjà données sont conservées. Les notifications déjà envoyées ne sont pas rappelées.

### Appeler un autre système

**Appeler un autre système (webhook)** envoie la fiche à une adresse d'un autre système, par exemple un outil d'achats ou un canal de discussion, sous forme de `POST` HTTPS avec un corps JSON. Il reste désactivé tant qu'un administrateur n'a pas listé les **hôtes autorisés** dans les [Paramètres](#parametres).

![Automatisations : la page Paramètres avec les hôtes autorisés et les secrets de signature](../assets/img/fr/130_admin_automatisations_parametres.png)

Vous renseignez l'**Adresse** et, si vous le souhaitez, un **Secret de signature**.

**Où un appel peut aller.**

- Uniquement vers une adresse `https://` dont l'hôte figure parmi les hôtes autorisés. La liste contient des noms d'hôte sans port : autoriser un hôte autorise tous ses ports.
- Uniquement vers des adresses publiques. Un hôte qui se résout en une adresse privée, de boucle locale ou interne est refusé, afin qu'une règle ne puisse pas atteindre les systèmes voisins de Turbo EA.
- Uniquement vers un serveur dont le certificat est émis par une autorité de certification publique.
- Une redirection n'est pas suivie, et l'autre système dispose de 10 secondes pour répondre. Toute réponse au statut 2xx compte comme livrée ; seul le code de statut est lu.
- L'appel quitte le serveur directement et ignore `HTTPS_PROXY`. Les webhooks ne fonctionnent donc pas sur un serveur qui n'atteint Internet qu'à travers un proxy.

**Ce qui est envoyé.**

```json
{
  "rule": {"id": "…", "name": "New provider, tell another system"},
  "trigger": "card.created",
  "card": {
    "id": "…", "type": "Provider", "subtype": null, "name": "Example Supplier",
    "description": "…", "status": "ACTIVE", "approval_status": "DRAFT",
    "lifecycle": {}, "attributes": {}, "data_quality": 40,
    "created_at": "…", "updated_at": "…"
  },
  "changes": null,
  "fire_key": "…",
  "timestamp": "2026-01-15T09:30:00+00:00"
}
```

- `card` contient aussi la référence et l'alias. Il ne contient jamais de valeurs de coût ou de licence, de personnes, de parent ni aucune autre fiche. Une règle sur les enquêtes envoie `survey` à la place, avec les valeurs que ses conditions peuvent lire.
- `changes` liste les champs modifiés avec leur ancienne et leur nouvelle valeur lorsque la règle a démarré sur une mise à jour, sans les valeurs de coût et de licence ; sinon c'est `null`.
- `trigger` est ce qui a déclenché la règle ; une exécution planifiée, la vérification nocturne et **Exécuter maintenant** envoient `schedule`.
- `fire_key` désigne la règle, la fiche et le moment où elle a correspondu, de sorte que deux appels peuvent porter la même clé. L'autre système peut s'en servir pour reconnaître un appel déjà reçu.
- Un corps de plus de 200 000 octets ne contient que l'identifiant et le nom de la fiche, sans modifications.

**Signature.** Avec un secret de signature, l'appel porte l'en-tête `X-Signature-256` : `sha256=` suivi du HMAC-SHA256 du corps brut, avec le secret comme clé. L'autre système le vérifie ainsi :

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

Une règle dont le secret a été supprimé échoue au lieu d'envoyer un appel non signé.

!!! warning "Un appel en échec n'est pas répété"
    Quand l'appel échoue, la fiche compte tout de même comme traitée, l'Activité indique la raison, et les actions qui suivent ne sont pas exécutées : placez le webhook **en dernier**. Pour le renvoyer, utilisez **Laisser agir à nouveau**, ou **Exécuter maintenant** avec **Inclure les fiches sur lesquelles elle a déjà agi**.

**Quand l'autre système ne répond pas.** Après trois appels consécutifs sans réponse, l'hôte est laissé tranquille pendant cinq minutes, quel que soit le port. Une modification faite pendant ce délai compte comme un appel en échec. Une exécution sur de nombreuses fiches (une planification, la vérification nocturne, **Exécuter maintenant**) s'arrête à la place, et les fiches qu'elle n'a pas atteintes attendent la prochaine exécution ; après **Exécuter maintenant** avec **Inclure les fiches sur lesquelles elle a déjà agi**, relancez-la. Un hôte qui répond, mais lentement, n'est pas laissé tranquille : chaque fiche peut prendre jusqu'à 10 secondes. Pendant ce temps, les règles déclenchées par une modification attendent, ainsi que les autres règles planifiées.

**Un appel par fiche.** Une règle qui réagit aux modifications fait un appel pour chaque fiche : mettez-la en pause avant un import volumineux.

!!! warning "Ne mettez pas de mot de passe dans l'adresse"
    Les personnes qui peuvent gérer les règles voient l'adresse complète, et un [transfert d'espace de travail](workspace-transfer.md) l'emporte dans le fichier. Celles qui ne peuvent que consulter les règles ne voient que l'hôte. Pour prouver l'origine d'un appel, utilisez un secret de signature. L'Activité affiche l'hôte et le code de statut d'un appel en échec, jamais le texte de la réponse.

### Autres options

- **Agir une fois par fiche** — la règle agit une fois sur une fiche, puis la laisse tranquille jusqu'à ce que la fiche ne corresponde plus aux conditions. Si elle correspond à nouveau plus tard, la règle agit de nouveau. Cette option est activée par défaut et empêche une règle de créer la même tâche à chaque modification d'une fiche.
- **Revérifier chaque nuit** — pour les règles qui démarrent à la création ou à la mise à jour d'une fiche : chaque nuit à 03:00 UTC, la règle vérifie également toutes les fiches du type. Utilisez-la pour des conditions qui deviennent vraies avec le temps et non par une modification, comme *fin de vie dans moins de 90 jours*.
- **Description** — une note pour vos collègues sur la raison d'être de la règle.

## Règles sur les enquêtes

Une règle peut porter sur les enquêtes elles-mêmes plutôt que sur des fiches : choisissez **Enquêtes** sous **Concerne**. Elle examine chaque enquête **active**, jusqu'à 200 par exécution, la plus récente en premier, et sert généralement à relancer les personnes qui n'ont pas répondu.

**Qui peut en écrire une.** Une personne a besoin de `automations.manage` et aussi de `surveys.manage`, et doit pouvoir voir chaque fiche. Il faut la même chose pour tester une telle règle, l'activer, l'exécuter maintenant et voir ses lignes dans l'activité. La désactiver ne nécessite pas `surveys.manage`. Une règle sur les fiches qui envoie une enquête exige aussi les deux autorisations, mais pas de voir toutes les fiches.

Une règle sur les enquêtes diffère d'une règle sur les fiches sur les points suivants :

- Elle ne s'exécute **Selon un planning**.
- Ses conditions portent sur l'enquête : le type de fiche cible, le nombre de jours depuis l'envoi, les demandes envoyées, les réponses reçues et manquantes, le taux de réponse en pourcentage et le nombre de personnes interrogées.
- Ses actions sont **Relancer les personnes**, **Notifier des personnes**, **Appeler un autre système (webhook)** et **Arrêter**. Elle ne peut avoir **Relancer les personnes** qu'une seule fois.
- **Agir une fois par fiche** et **Revérifier chaque nuit** ne s'appliquent pas.
- **Notifier des personnes** ne prend que des utilisateurs désignés, et ne touche que ceux qui peuvent gérer les enquêtes. Lorsque plusieurs enquêtes correspondent, chaque personne reçoit un récapitulatif.

### Relancer les personnes

**Relancer les personnes** prend un titre et un message, qui peuvent utiliser le nom de la règle, le nombre de demandes en attente, les noms des enquêtes et la date du jour. Chaque personne reçoit **une** relance pour toutes les enquêtes concernées auxquelles elle doit encore répondre. Avec une seule demande, elle ouvre le formulaire de réponse ; avec plusieurs, elle ouvre **Mes enquêtes**.

Deux limites maîtrisent les relances :

- **Attendre au moins (jours)** : le nombre de jours qui doivent s'être écoulés depuis l'envoi de l'enquête, ou depuis la dernière relance. De 1 à 365 ; 7 par défaut.
- **Au plus (par personne et par enquête)** : de 1 à 20 ; 3 par défaut.

Les deux sont comptés par personne et par enquête, **pour l'ensemble des règles**, de sorte que deux règles ne peuvent pas relancer deux fois la même personne au sujet de la même enquête pendant le délai d'attente. Les jours sont des jours calendaires en UTC.

Les personnes ne sont relancées qu'au sujet des fiches qu'elles peuvent ouvrir, et seulement si leur compte est actif. Une exécution prend en compte au plus 5 000 demandes en attente ; l'exécution suivante poursuit avec le reste. Un test indique combien de personnes seraient relancées et n'envoie rien.

Le type de notification est **Relance d’enquête** dans les [préférences de notification](../guide/notifications.md#preferences-de-notification) de chaque personne, avec l'e-mail activé par défaut.

## Modèles

L'onglet **Modèles** propose des règles prêtes à l'emploi, regroupées par objectif : gouvernance, cycle de vie, qualité des données et livraison. **Utiliser ce modèle** crée la règle, en pause, et l'ouvre dans l'éditeur afin que vous puissiez l'ajuster avant de l'activer. Les textes de ses tâches, risques et notifications sont rédigés dans votre langue.

Deux modèles de la qualité des données concernent les enquêtes :

- **Actualisation trimestrielle des données** : le premier jour de chaque trimestre, envoie une enquête au sujet des applications qui ne sont pas entièrement documentées. Elle recommence chaque trimestre tant que ces applications restent dans cet état. Son utilisation exige `surveys.manage`.
- **Relance hebdomadaire des enquêtes** : chaque lundi, relance les personnes qui doivent encore répondre à une enquête envoyée depuis au moins une semaine, au plus trois fois par enquête. Son utilisation exige `surveys.manage`.

Un modèle appelle un autre système :

- **Nouveau fournisseur, prévenir un autre système** : quand un fournisseur est créé, sa fiche est envoyée à un autre système, comme un outil d'achats. L'adresse est un exemple : renseignez la vôtre, sur un hôte autorisé, avant d'activer la règle.

![Automatisations : la page Modèles](../assets/img/fr/127_admin_automatisations_modeles.png)

Un modèle que cet espace de travail ne peut pas exécuter indique ce qui manque, par exemple un type de fiche, un champ ou un rôle de partie prenante qui a été supprimé.

## Test

**Test** montre ce que la règle *ferait*, sans rien écrire : d'abord les totaux (*mettrait à jour 3 fiches, ouvrirait 2 risques*), puis fiche par fiche. Vous pouvez tester une règle avant de l'enregistrer.

Pour les enquêtes, il indique aussi combien seraient envoyées, et à combien de personnes au sujet de combien de fiches, ou combien de personnes seraient relancées.

Un test lancé par vous ne couvre que les fiches que vous pouvez lire. Une condition sur les relations ne compte que les relations vers des fiches que vous pouvez lire. Il n'envoie aucune notification, et il ne retarde ni une exécution planifiée ni **Exécuter maintenant** de la même règle.

## Activer une règle

Utilisez le bouton de la liste ou **Activer** dans l'éditeur. Turbo EA propose l'option **Tester d'abord** ; c'est le choix recommandé pour une nouvelle règle.

Dès lors, la règle s'exécute d'elle-même : lorsque son événement survient, ou à son heure planifiée. La désactiver la remet **En pause** ; ce qu'elle a déjà fait n'est pas annulé.

## Exécuter maintenant

**Exécuter maintenant** fait examiner immédiatement toutes les fiches de son type par une règle. La règle doit être active. Avant de démarrer, Turbo EA indique ce qu'elle fera et propose l'option **Inclure les fiches sur lesquelles elle a déjà agi**.

Exécuter maintenant couvre chaque fiche du type de la règle et compte chaque relation, comme une exécution planifiée ou déclenchée par un événement. C'est pourquoi vous ne pouvez pas l'utiliser lorsque votre rôle masque certaines fiches ; un test reste disponible.

## Laisser agir à nouveau

**Laisser agir à nouveau** (dans le menu **⋮** de la règle) fait oublier à la règle les fiches sur lesquelles elle a déjà agi. Utilisez-le après avoir modifié ce que fait une règle, lorsque vous voulez appliquer la nouvelle version aux fiches que l'ancienne a déjà traitées. Pour une règle qui envoie une enquête, cela exige aussi `surveys.manage`.

## Activité

L'onglet **Activité** liste ce que les règles ont fait : quand, quelle règle, quelle fiche, ce qui a déclenché l'exécution, le résultat et un récapitulatif. Filtrez par règle, résultat ou fiche ; ouvrez une ligne pour le détail de chaque action.

![Automatisations : la page Activité](../assets/img/fr/126_admin_automatisations_activite.png)

Les enquêtes et les relances ont leurs propres lignes : *Enquête envoyée à 8 personnes au sujet de 12 fiches* (ou *Personne à interroger*), et *3 personnes relancées au sujet de 2 enquêtes* (ou *Personne à relancer*). Si l'une n'a pas pu être envoyée, la ligne indique pourquoi. Avec `surveys.manage`, une ligne concernant une enquête renvoie à ses résultats. Les lignes d'une règle sur les enquêtes ne sont affichées qu'aux personnes qui ont `surveys.manage` et peuvent lire chaque fiche.

Vous ne voyez que les exécutions sur les fiches que vous pouvez lire. Une exécution en échec indique la raison, et sa règle apparaît sous **Demande votre attention** dans la liste des règles. Une notification récapitulative a sa propre ligne (*Récapitulatif envoyé à 3 personnes au sujet de 12 fiches*) ; elle est affichée aux personnes qui peuvent lire chaque fiche.

L'activité conserve les 90 derniers jours. Les lignes plus anciennes sont supprimées ; les modifications elles-mêmes restent dans l'**Historique** de chaque fiche.

Une fiche sur laquelle des règles ont agi affiche une pastille dans son en-tête, par exemple **3 exécutions d’automatisation**, colorée selon le dernier résultat. Elle ouvre l'activité filtrée sur cette fiche.

### Annuler ce qu'une règle a fait

Tout ce qu'une exécution a modifié est regroupé en une seule entrée du [journal d'audit](audit-log.md), nommée d'après la règle. Chaque ligne de l'activité renvoie vers celle-ci. **Annuler** sur cette entrée défait les modifications de l'exécution apportées aux fiches, relations, étiquettes, parties prenantes, risques, décisions et tâches encore ouvertes.

Dans l'onglet **Historique** d'une fiche, une modification faite par une règle s'affiche sous la forme **Automatisation : _nom de la règle_**.

## Ce qui déclenche les règles, et ce qui ne le fait pas

Une règle réagit à une modification quel que soit son auteur : une personne dans l'application, un import Excel, un import de catalogue, la synchronisation ServiceNow, un assistant IA via le serveur MCP, ou un programme via l'API. Un import d'espace de travail et une migration de plateforme comptent aussi : chaque fiche qu'ils créent déclenche les règles qui réagissent à une fiche créée ; mettez donc ces règles en pause d'abord si vous ne voulez pas qu'elles agissent sur les fiches importées.

Les **modifications propres à une règle ne déclenchent jamais de règles**, ni elle-même ni une autre règle. C'est ce qui empêche les règles de se déclencher mutuellement en boucle. Si deux choses doivent se produire, placez les deux actions dans une seule règle.

## Ce que modifie la modification d'une règle

Une modification faite par une règle est une modification ordinaire de la fiche :

- les champs calculés qui en dépendent sont recalculés
- le score de qualité des données est mis à jour
- les personnes qui suivent la fiche sont notifiées, comme pour toute autre modification
- une fiche qu'une personne a ouverte se rafraîchit et indique que la modification provient d'une automatisation
- une fiche approuvée devient **Défectueux**, comme après toute modification

## Ce qu'une règle ne peut pas faire

- **Modifier une fiche d'organisation.** Les fiches d'organisation ne peuvent être modifiées que par un administrateur, et une règle n'est pas une personne. L'éditeur vous avertit lorsque vous choisissez Organisation comme type de fiche ; une exécution sur une telle fiche est consignée comme échouée.
- **Définir une date que gère la chronologie du projet.** Les dates d'initiative associées à la chronologie PPM ne sont modifiées que depuis le plan de projet.
- **Signer, remplacer ou révoquer une décision.** Une règle ne fait que rédiger des brouillons.
- **Clôturer une enquête ou appliquer ses réponses.** Une règle ne fait qu'envoyer des enquêtes et des relances.
- **Rappeler une notification.** Annuler une exécution ne retire pas les notifications déjà envoyées à cause d'elle.
- **Rappeler un appel à un autre système.** Annuler une exécution n'informe pas l'autre système ; ce qu'il a fait de l'appel reste acquis.

## Paramètres

L'onglet **Paramètres** (nécessite `automations.manage`) :

| Paramètre | Signification | Par défaut |
|-----------|---------------|------------|
| **Personne de repli** | Qui reçoit une tâche, une notification, un rôle ou la responsabilité d'un risque lorsque la règle ne désigne personne. Comme cette personne peut recevoir des rôles, la modifier nécessite aussi `automations.grant_roles` | Aucune |
| **Fiches par analyse planifiée** | Le nombre maximal de fiches d'un type qu'une exécution planifiée lit avant de s'arrêter (de 100 à 20 000) | 2 000 |
| **Regrouper les notifications pendant (minutes)** | Minutes pendant lesquelles les notifications ultérieures de la même règle, destinées à la même personne, sont retenues et envoyées sous forme d'un seul récapitulatif (de 0 à 1 440). À 0, chacune est envoyée immédiatement | 15 |
| **Hôtes autorisés** | Les hôtes qu'un webhook peut appeler, sur n'importe quel port, jusqu'à 50. Saisissez chaque nom sans schéma, port ni chemin. Une liste vide garde les webhooks désactivés | Vide |

Dessous, **Secrets de signature** contient jusqu'à 20 secrets nommés, avec lesquels une règle peut signer ses appels de webhook. Un nom comprend des lettres minuscules, des chiffres, des tirets et des tirets bas ; un secret fait de 16 à 500 caractères et n'est jamais réaffiché après l'enregistrement. Enregistrer un secret sous un nom existant le remplace. Supprimer un secret fait échouer les règles qui signent avec lui. L'ajout, le remplacement et la suppression d'un secret sont enregistrés dans le [journal de sécurité et d'administration](audit-log.md), sans sa valeur.

Les paramètres, les hôtes autorisés et les secrets de signature appartiennent à cette instance : un [transfert d'espace de travail](workspace-transfer.md) ne les transporte pas. Il transporte en revanche les règles, qui arrivent en pause.

## Bon à savoir

- **Des événements peuvent être manqués.** Une règle réagit à une modification en quelques secondes, mais si le serveur redémarre à cet instant précis, l'événement est perdu. Activez **Revérifier chaque nuit** pour les règles qui ne doivent manquer aucune fiche.
- **Un seul processus backend.** Les automatisations conservent leur file d'événements et leurs tâches en cours dans la mémoire du backend. Elles sont conçues pour un déploiement avec un seul processus backend, comme le reste des fonctions en direct de Turbo EA.
- **Un test ou une exécution immédiate longue est oublié après un redémarrage.** La page indique alors qu'elle a perdu la trace de l'exécution ; rien ne reste à moitié fait qu’une nouvelle exécution ne reprendrait pas.
- **Les règles créées à partir de données de démonstration sont en pause.** Une instance de démonstration contient quelques règles d'exemple ; aucune n'agit tant que vous ne les activez pas.
