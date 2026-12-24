# Automations

**Automations** (**Admin > Automations**) lets an administrator write **rules** that keep the inventory in order without anyone having to remember: *when* something happens to a card, *if* the card looks a certain way, *then* do something about it.

![Automations: the list of rules](../assets/img/en/124_admin_automations.png)

## What a rule is

A rule is about one card type, or about [surveys](#rules-about-surveys), and has three parts:

| Part | Question it answers | Example |
|------|---------------------|---------|
| **When** | What starts the rule? | An Application is updated |
| **If** | Which cards does it concern? | Nobody is Technical Owner |
| **Then** | What should happen? | Raise a risk and create a to-do |

The page shows every rule as a sentence in plain words, so you can read what it does without opening it.

Examples of what rules are used for:

- Create a to-do for the person who created an Application that has no business capability
- Raise a risk for an active Application that has no Technical Owner
- Draft a decision when an Application enters its phase-out
- Tag every card that has not been reviewed for a year
- Survey the owners of mission-critical Applications whose data quality is low
- Remind the people who have not answered a survey

## Who can do what

Three permissions, set in **Admin > Users & Roles**:

| Permission | What it allows |
|------------|----------------|
| `automations.view` | See the rules and the **Activity** page |
| `automations.manage` | Create, edit, test, turn on, run and delete rules; change the settings |
| `automations.grant_roles` | Write rules that assign or remove a stakeholder role, giving people that role's card permissions (cost access included) |

By default only the **Admin** role holds them.

!!! warning "A rule can change any card it matches"
    A rule acts with the system's authority, not with the authority of the person who wrote it. Whoever holds `automations.manage` can therefore write a rule that changes cards they can only read. Give this permission only to people you trust with the whole inventory. `automations.grant_roles` is separate because a stakeholder role gives the person who receives it permissions on the card.

Two limits apply to a person who holds `automations.manage` without seeing everything:

- **Hidden cards.** If your role hides some cards from you, you can read rules, test them (except [rules about surveys](#rules-about-surveys)), turn them off and delete them, but you cannot save a rule, turn one on, run one now, let one act again or change the settings: a rule runs on every card of its type, including the cards you cannot see.
- **Costs.** A condition on a cost field needs the permission to see costs. An action that writes a cost field needs the permission to change costs as well. Without them you can still read such a rule, turn it off or delete it, but you cannot save, test, turn on or run it.

A rule keeps running when its author loses the permission or leaves: the permission decides who may write rules, not whether a stored rule runs. The same holds when you later hide cards from a role: the rules its members saved before stay on and keep running on every card. Review those rules when you restrict a role.

A rule can name a specific card, for example the parent to move a card under. When you open a rule that names a card you are not allowed to read, the editor shows **A card you cannot see** in its place, without the card's name. You can leave it as it is or replace it with a card you can read.

A rule that names a card or a person that was deleted since says so in the list of things to fix, and cannot be turned on until you replace it. An archived card and a deactivated person still count as there.

Creating, editing, turning on or off and deleting a rule is recorded in the [Security & admin log](audit-log.md). The entry of an edit says who changed which rule and which part of it: the trigger, a condition, an action, the order of the actions or an option. It does not list the old and new values.

## Creating a rule

1. Open **Admin > Automations** and click **New rule**
2. Give the rule a name
3. Fill in the three steps: **When**, **If**, **Then**
4. Click **Save**

A new rule is saved **Paused**. It does nothing until you turn it on.

![Automations: a rule open in the editor](../assets/img/en/125_admin_automations_editor.png)

Next to the steps, **In plain words** shows the sentence the rule reads as, and a list of the things still to fix. Click an item in the list to jump to its field. A rule with something to fix can be saved, but it cannot be turned on.

### 1 · When

Under **About**, choose a card type or **Surveys** (see [Rules about surveys](#rules-about-surveys)). Then choose what starts the rule:

| It starts | Meaning |
|-----------|---------|
| **When the card is created** | A card of this type is created |
| **When the card is updated** | A card of this type is changed. You can narrow it to a change of specific fields |
| **When the card is archived** | A card of this type is archived |
| **When the card is restored** | An archived card of this type is restored |
| **When a relation is added** | A relation of the chosen relation type is added to a card of this type |
| **When a relation is removed** | A relation of the chosen relation type is removed from a card of this type |
| **When a to-do is completed** | A to-do linked to a card of this type is marked as done |
| **On a schedule** | At fixed times: every hour, day, week, month or quarter |

For a schedule you choose how often and at what time, and the editor shows the next run in your own time zone and in UTC. **Advanced** shows the underlying five-field expression for cases the form does not cover. Schedules run in UTC.

Changing the card type clears the conditions and the actions, because they depend on the type's fields. The editor asks before it does so.

### 2 · If

Conditions decide which cards the rule concerns. A rule with no condition concerns every card of the type.

- Each condition compares one thing about the card with a value: a field, the lifecycle, the subtype, the approval status, the data quality, a stakeholder role (*has nobody*, *has somebody*), a relation (*has none*, *has at least*), tags, the end-of-life date, or how long ago the card was changed.
- Conditions are combined with **All of these** or **Any of these**.
- **Add group** nests a second set of conditions inside the first, for example *all of these: status is Approved, and any of these: A or B*. Groups nest one level deep.

### 3 · Then

Actions run in the order shown; use the arrows to reorder them. A rule can have up to 25.

| Action | What it does |
|--------|--------------|
| **Set a field** | Writes a value into one of the card's fields |
| **Clear a field** | Empties a field |
| **Set a lifecycle date** | Sets the date of a lifecycle phase |
| **Set the subtype** | Changes the card's subtype |
| **Set the parent** | Moves the card under another card |
| **Set the name** | Renames the card |
| **Set the description** | Replaces the description |
| **Set tags** | Adds or removes tags |
| **Create a related card** | Creates a new card and relates it to this one |
| **Link a relation** | Relates the card to an existing card |
| **Archive the card** | Archives the card |
| **Assign a stakeholder role** | Gives a person a role on the card (needs `automations.grant_roles`) |
| **Remove a stakeholder role** | Takes a role away from a person (needs `automations.grant_roles`) |
| **Create a to-do** | Creates a to-do linked to the card, for a person you name or for whoever holds a role |
| **Raise a risk** | Creates a risk in the Risk Register, linked to the card |
| **Update a risk** | Changes the risk this rule raised earlier for the same card |
| **Draft a decision** | Creates an architecture decision as a draft. A rule never signs a decision |
| **Notify people** | Sends a notification to the people you choose (see [Notifying people](#notifying-people)) |
| **Send a survey** | Asks the holders of stakeholder roles to review fields of the matched cards (see [Send a survey](#send-a-survey)). Only for a rule that runs on a schedule |
| **Remind people** | Reminds the people who have not answered a survey (see [Rules about surveys](#rules-about-surveys)). Only for a rule about surveys |
| **Call another system (webhook)** | Sends the card to an address of another system over HTTPS (see [Call another system](#call-another-system)) |
| **Stop** | Ends the rule here for this card |

Texts such as a to-do's title can contain placeholders, for example `{{card.name}}`, which are filled in with the card's values when the rule acts. A placeholder for a cost field is left empty, because the text may be read by people who are not allowed to see costs.

Where an action needs a person, you can name a user or point at someone the card already knows: the card's creator, whoever last changed it, or the holders of a stakeholder role. When that turns out to be nobody, the **fallback person** from the settings takes their place.

### Notifying people

**Notify people** takes one or more recipients, a title and a message. A recipient can be a user you name or someone the card already knows, such as the holders of a stakeholder role.

![Automations: the Notify people action](../assets/img/en/128_admin_automations_notify.png)

A rule does not flood people:

- When a rule runs over many cards at once (a schedule, the nightly check, **Run now**), each person receives **one** notification that lists the cards.
- When a rule reacts to changes as they happen, the first notification is sent at once. What follows within the next minutes is held and sent together as one **summary**. How long is the **Group notifications for** setting. An import that changes 300 cards therefore sends one notification first and then one summary per period, never 300.

A summary opens its details in the app: the rule and one chip per card. The **summary title** of the action is used for it; it can contain `{{rule.name}}`, `{{count}}` and `{{cards}}`.

A person is told only about cards they can read: a card they cannot read is left out of the summary, and a notification about only such cards is not sent. A summary already delivered leaves that person's list when one of its cards is later deleted or hidden from them. A notification never names another card, so the placeholders for the two ends of a relation are not offered here. Each person decides in their [notification preferences](../guide/notifications.md#notification-preferences) whether **Automation Notice** reaches the bell, their inbox or neither; e-mail is off by default.

### Send a survey

**Send a survey** makes a rule send a [survey](surveys.md) about the cards it matches, for example every quarter about the applications that are not fully documented. It is offered only to a rule that runs **On a schedule**, and a rule can have it only once. Such a rule can run at most once a day.

![Automations: the Send a survey action](../assets/img/en/129_admin_automations_survey.png)

You fill in:

- **Survey name**, **Message** and **Description**. They can use the rule's name and today's date, but no card values and no counts, because the same text goes to everybody.
- **Roles to ask**: the stakeholder roles whose holders are asked.
- **Fields to review**: up to 20 fields of the card type, each set to **Confirm** or **Update**. Cost fields are not offered.

One run sends **one** survey for all its cards, up to 500. Each person is asked only about cards they can open, and only if their account is active and has not expired. Each person gets one notification, however many cards they are asked about. A card with nobody to ask is left out. When nobody can be asked about any of the matched cards, no survey is sent; with **Act once per card** those cards count as handled and are not asked later, until they stop matching the conditions or you use **Let it act again**.

The survey is a normal survey with no author: you follow the answers, apply them and close it in **Admin > Surveys**. A rule never closes a survey and never applies an answer.

**More than 500 cards.** The cards beyond the first 500 are not touched: none of the rule's actions run on them, and they wait for the next run. A rule with **Act once per card** turned off meets the same first 500 every time, so narrow its conditions.

**When the survey cannot be sent.** Activity says why. With **Act once per card** turned on, the next run sends the survey and repeats none of the rule's other actions. A card that no longer matches the conditions by then is not asked. A rule with **Act once per card** turned off runs all its actions again, as it always does.

!!! warning "Do not let a survey rule change the field its conditions read"
    If another action of the same rule already took a card out of the rule's own conditions (it filled the field that the condition expects to be empty, for example) and the survey then fails to send, that card is **not** asked. You can still send a survey by hand.

**Rollback** of the run in the [Audit Log](audit-log.md) closes the survey and withdraws the requests nobody has answered yet. Answers already given are kept. Notifications already sent are not recalled.

### Call another system

**Call another system (webhook)** sends the card to an address of another system, for example a purchasing tool or a chat channel, as an HTTPS `POST` with a JSON body. It is off until an administrator lists the **allowed hosts** in [Settings](#settings).

![Automations: the Settings page with the allowed hosts and the signing secrets](../assets/img/en/130_admin_automations_settings.png)

You fill in the **Address** and, if you want, a **Signing secret**.

**Where a call can go.**

- Only to an `https://` address whose host is in the allowed hosts. The list holds host names without a port: allowing a host allows all its ports.
- Only to public addresses. A host that resolves to a private, loopback or otherwise internal address is refused, so a rule cannot reach the systems next to Turbo EA.
- Only to a server whose certificate is issued by a public certificate authority.
- A redirect is not followed, and the other system has 10 seconds to answer. Any answer with a 2xx status counts as delivered; only the status code is read.
- The call leaves the server directly and ignores `HTTPS_PROXY`. Webhooks therefore do not work on a server that may reach the internet only through a proxy.

**What is sent.**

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

- `card` also carries the reference and the alias. It never carries cost or license values, people, the parent or any other card. A rule about surveys sends `survey` instead, with the values its conditions can read.
- `changes` lists the changed fields with their old and new value when the rule started on an update, without cost and license values; otherwise it is `null`.
- `trigger` is what started the rule; a scheduled run, the nightly check and **Run now** send `schedule`.
- `fire_key` names the rule, the card and the time it matched, so two calls can carry the same one. The other system can use it to recognise a call it already received.
- A body over 200,000 bytes carries only the card's id and name, and no changes.

**Signing.** With a signing secret, the call has the header `X-Signature-256`: `sha256=` followed by the HMAC-SHA256 of the raw body, keyed with the secret. The other system checks it like this:

```python
import hashlib, hmac

def is_from_turbo_ea(secret: str, raw_body: bytes, header: str) -> bool:
    digest = hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest("sha256=" + digest, header)
```

A rule whose secret was deleted fails instead of sending an unsigned call.

!!! warning "A failed call is not repeated"
    When the call fails, the card still counts as handled, Activity says why, and the actions after it do not run: put the webhook **last**. To send it again, use **Let it act again**, or **Run now** with **Include cards it already acted on**.

**When the other system does not answer.** After three calls in a row without an answer, the host is left alone for five minutes, whatever the port. A change made in that time counts as a failed call. A run over many cards (a schedule, the nightly check, **Run now**) stops instead, and the cards it did not reach wait for the next run; after **Run now** with **Include cards it already acted on**, start it again. A host that answers, but slowly, is not left alone: each card can take up to 10 seconds. Meanwhile the rules started by a change wait, and so do the other scheduled rules.

**One call per card.** A rule that reacts to changes makes one call for each card: pause it before a large import.

!!! warning "Do not put a password in the address"
    People who can manage rules see the whole address, and a [workspace transfer](workspace-transfer.md) carries it in the file. People who can only view rules see the host alone. To prove where a call comes from, use a signing secret. Activity shows the host and the status code of a failed call, never the text of the answer.

### More options

- **Act once per card** — the rule acts on a card once, then leaves it alone until the card stops matching the conditions. When it matches again later, the rule acts again. This is on by default and is what keeps a rule from creating the same to-do every time a card is edited.
- **Check again every night** — for rules that start when a card is created or updated: every night at 03:00 UTC the rule also checks all cards of the type. Use it for conditions that become true with time and not through an edit, such as *end of life within 90 days*.
- **Description** — a note for your colleagues about why the rule exists.

## Rules about surveys

A rule can be about the surveys themselves instead of about cards: choose **Surveys** under **About**. It checks every **active** survey, up to 200 per run, newest first, and is typically used to chase the people who have not answered.

**Who can write one.** A person needs `automations.manage` and also `surveys.manage`, and must be able to see every card. The same is needed to test such a rule, turn it on and run it now, and to see its rows in Activity. Turning it off does not need `surveys.manage`. A card rule that sends a survey needs both permissions too, but not a view of every card.

A rule about surveys differs from a card rule in these ways:

- It runs only **On a schedule**.
- Its conditions read the survey: the target card type, the days since it was sent, the requests sent, the answers received and missing, the completion in percent and the number of people asked.
- Its actions are **Remind people**, **Notify people**, **Call another system (webhook)** and **Stop**. It can have **Remind people** only once.
- **Act once per card** and **Check again every night** do not apply.
- **Notify people** takes named users only, and reaches only those who can manage surveys. When several surveys match, each person gets one summary.

### Reminding people

**Remind people** takes a title and a message, which can use the rule's name, the number of requests waiting, the survey names and today's date. Each person gets **one** reminder for all the matched surveys they still owe an answer to. With one request it opens the answer form; with several it opens **My Surveys**.

Two limits keep reminders in check:

- **Wait at least (days)**: how many days must have passed since the survey was sent, or since the last reminder. From 1 to 365; 7 by default.
- **At most (per person and survey)**: from 1 to 20; 3 by default.

Both are counted per person and survey **across all rules**, so two rules cannot remind the same person twice about the same survey within the waiting time. Days are calendar days in UTC.

People are reminded only about cards they can open, and only with an active account. A run considers at most 5,000 waiting requests; the next run goes on with the rest. A test run says how many people would be reminded and sends nothing.

The notification type is **Survey Reminder** in each person's [notification preferences](../guide/notifications.md#notification-preferences), with e-mail on by default.

## Templates

The **Templates** tab offers ready-made rules, grouped by purpose: governance, lifecycle, data quality and delivery. **Use this template** creates the rule, paused, and opens it in the editor so you can adjust it before turning it on. The texts of its to-dos, risks and notifications are written in your language.

Two templates under data quality concern surveys:

- **Quarterly data refresh**: on the first day of every quarter, sends one survey about the applications that are not fully documented. It asks again every quarter for as long as they stay so. Using it needs `surveys.manage`.
- **Weekly survey reminder**: every Monday, reminds the people who still owe an answer to a survey sent at least a week ago, at most three times per survey. Using it needs `surveys.manage`.

One template calls another system:

- **New provider, tell another system**: when a Provider is created, sends its card to another system, such as a purchasing tool. Its address is a placeholder: set your own, on an allowed host, before you turn the rule on.

![Automations: the Templates page](../assets/img/en/127_admin_automations_templates.png)

A template that this workspace cannot run says what is missing, for example a card type, a field or a stakeholder role that was removed.

## Test run

**Test run** shows what the rule *would* do, and writes nothing: first the totals (*would update 3 cards, raise 2 risks*), then card by card. You can test a rule before saving it.

For surveys it also says how many would be sent, and to how many people about how many cards, or how many people would be reminded.

A test run started by you covers only the cards you can read. A condition on relations counts only the relations to cards you can read. It sends no notification, and it does not delay a scheduled run or **Run now** of the same rule.

## Turning a rule on

Use the switch in the list, or **Turn on** in the editor. Turbo EA offers to **test it first**; that is the recommended choice for a new rule.

From then on the rule runs by itself: when its event happens, or at its scheduled time. Turning it off returns it to **Paused**; nothing it already did is undone.

## Run now

**Run now** makes a rule check all cards of its type immediately. The rule must be on. Before it starts, Turbo EA says what it will do and asks whether to **include cards it already acted on**.

Run now covers every card of the rule's type and counts every relation, like a scheduled run or a run started by an event. That is why you cannot use it when your role hides some cards from you; a test run stays available.

## Let it act again

**Let it act again** (in the rule's **⋮** menu) makes the rule forget which cards it already acted on. Use it after changing what a rule does, when you want the new version applied to cards the old one already handled. For a rule that sends a survey, this also needs `surveys.manage`.

## Activity

The **Activity** tab lists what the rules did: when, which rule, which card, what started the run, the outcome and a summary. Filter by rule, outcome or card; open a row for the detail of each action.

![Automations: the Activity page](../assets/img/en/126_admin_automations_activity.png)

Surveys and reminders have rows of their own: *Survey sent to 8 people about 12 cards* (or *Nobody to ask*), and *3 people reminded about 2 surveys* (or *Nobody to remind*). If one could not be sent, the row says why. With `surveys.manage`, a row about a survey links to its results. The rows of a rule about surveys are shown only to people with `surveys.manage` who can read every card.

You see only the runs on cards you can read. A failed run says why, and its rule appears under **Needs attention** in the list of rules. A summary notification has a row of its own (*Summary sent to 3 people about 12 cards*); it is shown to people who can read every card.

Activity keeps the last 90 days. Older rows are deleted; the changes themselves stay in each card's **History**.

A card that rules acted on shows a chip in its header, for example **3 automation runs**, coloured by the last outcome. It opens Activity filtered on that card.

### Undoing what a rule did

Everything a run changed is grouped as one entry in the [Audit Log](audit-log.md), named after the rule. Each row in Activity links to it. **Rollback** on that entry undoes the run's changes to cards, relations, tags, stakeholders, risks, decisions and to-dos that are still open.

In a card's **History** tab, a change made by a rule is shown as **Automation: _rule name_**.

## What starts rules, and what does not

A rule reacts to a change whoever makes it: a person in the app, an Excel import, a catalogue import, the ServiceNow sync, an AI assistant through the MCP server, or a program through the API. A workspace import and a platform migration count too: every card they create starts the rules that react to a created card, so pause those rules first when you do not want them to act on imported cards.

A rule's **own changes never start rules** — neither itself nor another rule. This is what prevents rules from triggering each other in a loop. If you need two things to happen, put both actions in one rule.

## What a rule's change sets off

A change made by a rule is a normal change to the card:

- calculated fields that depend on it are recomputed
- the data quality score is updated
- the people who follow the card are notified, as they would be for any other change
- a card someone has open refreshes, and says the change was made by an automation
- an approved card becomes **Broken**, as after any edit

## What a rule cannot do

- **Change an Organization card.** Organization cards can be changed only by an administrator, and a rule is not a person. The editor warns you when you choose Organization as the card type; a run on such a card is recorded as failed.
- **Set a date the project timeline owns.** Initiative dates that are mapped to the PPM timeline are changed only from the project plan.
- **Sign, replace or revoke a decision.** A rule only drafts.
- **Close a survey or apply its answers.** A rule only sends surveys and reminders.
- **Recall a notification.** Rolling back a run does not withdraw the notifications already sent because of it.
- **Recall a call to another system.** Rolling back a run does not tell the other system; what it did with the call stays done.

## Settings

The **Settings** tab (needs `automations.manage`):

| Setting | Meaning | Default |
|---------|---------|---------|
| **Fallback person** | Who receives a to-do, a notification, a role or the ownership of a risk when the rule points at nobody. Because this person can receive roles, changing it also needs `automations.grant_roles` | None |
| **Cards per scheduled scan** | The most cards of one type a scheduled run reads before it stops (100 to 20,000) | 2,000 |
| **Group notifications for** | Minutes during which later notifications of the same rule to the same person are held and sent as one summary (0 to 1,440). With 0 each one is sent at once | 15 |
| **Allowed hosts** | The hosts a webhook can call, on any port, up to 50. Write each name without a scheme, port or path. An empty list keeps webhooks off | Empty |

Below them, **Signing secrets** holds up to 20 named secrets a rule can sign its webhook calls with. A name takes lower-case letters, digits, dashes and underscores; a secret takes 16 to 500 characters and is never shown after you save it. Saving one under an existing name replaces it. Deleting one makes the rules that sign with it fail. Adding, replacing and deleting a secret is recorded in the [Security & admin log](audit-log.md), without its value.

The settings, the allowed hosts and the signing secrets belong to this instance: a [workspace transfer](workspace-transfer.md) does not carry them. It does carry the rules, which arrive paused.

## Good to know

- **Events can be missed.** A rule reacts to a change within a few seconds, but if the server restarts at that moment the event is lost. Turn on **Check again every night** for rules that must not miss a card.
- **One backend process.** Automations keeps its queue of events and its running jobs in the memory of the backend. It is designed for a deployment with a single backend process, like the rest of Turbo EA's live features.
- **A long test run or Run now is forgotten after a restart.** The page then says it lost track of the run; nothing is left half done that a new run would not pick up.
- **Rules created from demo data are paused.** A demo instance contains a few example rules; none of them acts until you turn it on.
