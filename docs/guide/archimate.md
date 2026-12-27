# ArchiMate Diagrams

The **ArchiMate** editor draws [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/) diagrams on top of your cards: you place elements from the standard notation (Business Process, Application Component, Node and so on), connect them with the relationships the language allows, and optionally link each element to a card of your inventory. A diagram is stored as an **ArchiMate Model Exchange File** (the Open Group XML format, version 3.1), so it can be exchanged with other ArchiMate tools.

The module is off by default. When it is enabled, your permissions determine which diagrams you can open or edit. Publishing and embedding are unavailable.

The top row shows the diagram name, **Card colors**, **Show on card** and **Sync**. The second row holds the drawing tools, zoom, SVG export and the properties panel. **Dot grid** toggles the background grid. Your browser remembers that choice for each diagram.

## Turn the module on

1. Open **Admin → Settings** and find the **ArchiMate diagrams** card (next to the other module switches).
2. Switch it on. The card shows **ArchiMate is on**.
3. Switch it off again at any time. Diagrams are kept; the pages are simply unreachable while the module is off, and anyone who follows a direct link sees the standard "module disabled" placeholder.

## Open a diagram

While the module is on, ArchiMate diagrams are created and opened from the **Diagrams** page, and from the **Resources** tab of any card they reference. `/admin/architectureStudio` is still the list of your ArchiMate diagrams, where you can create, open and delete them; it needs a permission on at least one ArchiMate layer and the module switched on. In the editor, **Back** returns to the page you came from.


### Check the ArchiMate version

Look beside the diagram name for **ArchiMate 3.2**. This label identifies the modelling rules used by the diagram. It also appears in a filtered, read-only view. Existing diagrams use 3.2. The version stays fixed after creation, even when an administrator switches catalogs. The XML exchange format remains 3.1.

![ArchiMate 3.2 beside the diagram name in the editor](../assets/img/en/122_archimate_editor_version.png)

## Your first diagram

To start from an existing landscape, open the [Dependencies report](reports.md#dependencies-report) or a card's Dependencies section. **Create native ArchiMate diagram** takes the cards and relationships you review and opens them in the editor at their positions in the dependency view. A shape you choose during creation applies to this diagram only. Later mapping changes leave its saved shapes and relationships intact.

When you create a native diagram from the gallery, Architecture Studio, a deliverable or Dependencies, **ArchiMate version** starts at **3.2**. **4.0** is disabled until the 4.0 editor is available.

![New diagram with 3.2 selected and 4.0 unavailable](../assets/img/en/121_archimate_create_version.png)

1. In Architecture Studio, select **New ArchiMate diagram**, enter a **Name**, keep **3.2** and pick a [viewpoint](#viewpoints). Choose the **blank** starter or one of the viewpoint's examples to open the editor.
2. **Drop elements.** The palette lists the element types grouped by layer (Strategy, Business, Application, Technology, Physical, Motivation, Implementation & Migration, Other). Drag an entry onto the canvas, or use the keyboard: move to an entry and press **Enter** or **Space** to drop the element at the centre of the visible area. A new element opens its name for editing straight away.
3. **Draw a relationship.** Select an element: the context pad around it offers **Draw** *relationship* entries. Pick one, then click the target element. Only the pairs the ArchiMate relationship table allows can be connected: an entry is offered only if the language allows that relationship from this element to some element type, and a target the table does not allow is refused. Select a connection to change its **access type** (for Access) or its direction (for Association).
4. **Link an element to a card.** Select the element and use the context pad:
    - **Link to a card** opens a picker limited to the card types that map to this element type (see [The mapping](#mapping)).
    - **Create a card** asks for a card type and a name, creates the card and links it in one step.
    - **Open the linked card** and **Unlink the card** appear once a card is linked.

    Links are always explicit. Dropping an element **never** creates a card, and removing an element from the diagram (**Remove from the diagram**) **never** deletes a card. On save, the set of cards the diagram links to is synced with it, as for other diagrams.
5. **Save.** The editor saves by itself three seconds after your last change; the **Save** button saves immediately. The status shows *Saving…*, *Saved* or *Unsaved changes*.

!!! warning "A failed save stays on screen"
    If a save fails, the error remains visible with a **Try again** button, the diagram stays marked as unsaved and nothing is silently dropped. Leaving the page (closing the tab, using the browser's Back button or opening another page of the app) while there are unsaved or failed changes asks for confirmation first.

## Format shapes and relationships

Select a shape and open its properties. **Border colour** changes the outline independently of the fill. Under **Text**, choose a font, a size from 8 to 48 px and a text colour. Combine horizontal and vertical alignment to position the name. The editor keeps the full name when only part of it fits. Each occurrence of the same element can have its own style.

![Object properties showing border, text colour and alignment](../assets/img/en/118_archimate_object_style.png)

Select a relationship to set **Line colour**, including the arrowhead. Drag its name to move the text while keeping the line and its endpoints in place. Press **Esc** to cancel a drag. When the name has focus, use the arrow keys to move it in small steps. Double-click to edit it.

Right-click the line or its name and choose **Horizontal** or **Vertical**. The same choices appear in the properties panel after a single click. An unnamed relationship needs a name first. **Recenter name** removes the offset while keeping the orientation. **Straight** and **Orthogonal** change only the route.

![Relationship properties with a moved vertical name](../assets/img/en/119_archimate_relationship_name.png)

When you select several shapes or several relationships, **Mixed** indicates different values. Only the settings you change apply to the selection. **Reset style** restores the default appearance while keeping the routing and local name.

## Review inventory changes with Sync

Use **Sync** to compare the saved diagram with inventory and current mappings. The editor saves pending changes first and pauses editing during review. A faded shape or line can indicate a missing link or a difference. If the inventory check fails, choose **Retry inventory check** before deciding what to change.

The review opens with every proposal unchecked. Select the changes you want.

| Group | What happens when you confirm |
|---|---|
| Inventory → diagram | **Refresh name** copies the current card name to the selected shape. The card and other occurrences keep their names. |
| Mapping → diagram | Update a shape or relationship to match the current mapping. Choose a compatible type when prompted. A structural change shared with another view can be blocked. |
| Diagram → inventory | Link a line to an existing relation or create a permitted relation between linked cards. Check the inventory direction and any required attributes. |

![Sync review with separate proposals for the diagram and inventory](../assets/img/en/116_archimate_sync_review.png)

**Detach reference** keeps the line in the diagram and leaves the inventory relation intact. **Keep diagram-only** excludes an unlinked line from Sync. To reconsider it later, select the line and choose **Include in Sync**.

Choose **Summary** to check how many diagram changes, links and new inventory relations will be applied. **Back** keeps your selection. **Cancel** exits review before submission. **Confirm** applies the selection together. If another user has saved a different revision, review that revision before trying again.

![Confirmation showing the number of changes, links and new relations](../assets/img/en/117_archimate_sync_confirm.png)

!!! warning "Undo changes only the drawing"
    Undo restores the previous diagram. Relations created in inventory remain there. If a submission loses its connection, editing stays locked until the result is known. Use **Retry** to check the same submission.

### Card permissions

The linked card summary is read-only. Choose **Open the linked card** to edit the card with your usual permissions. A diagram editor who can only read a card can still refresh the label on a shape. Creating an inventory relation requires separate permission.

If a card referenced in the model becomes unavailable, the diagram opens as a filtered, read-only view. Hidden items and their connections are omitted. An association that exists only in the database, outside the model, does not by itself block editing.

![Filtered diagram showing only the content available to the viewer](../assets/img/en/120_archimate_filtered_view.png)

## Viewpoints {#viewpoints}

A **viewpoint** is a predefined selection of ArchiMate element and relationship types for one audience or concern. Every ArchiMate diagram is created in one viewpoint, and the viewpoint decides which element types the palette offers.

- **Choosing one.** The picker lists the catalog. Pick a viewpoint, then its **blank** starter or one of its **examples** (a ready-made diagram). The starter is the diagram's content from the first save.
- **Linked cards.** The picker's **Linked cards** field offers the cards whose card type maps to an element the viewpoint allows. Each card you select is drawn as a node of that element on the starter.
- **The palette.** The editor offers only the element types the viewpoint allows, plus the **Other** layer (Grouping, Location and the junctions), which every viewpoint keeps. A diagram created before viewpoints existed has no viewpoint and offers the full palette.

Administrators maintain the catalog in **Admin → Metamodel → Architecture Studio → Viewpoint Catalog**. Each row shows the viewpoint's icon, name, layer, domains, whether it is built in or custom, its status and the number of allowed objects. Hidden viewpoints stay in the list, dimmed.

- **Built-in viewpoints** cannot be deleted. **Delete** hides them, and the eye icon restores them.
- **Custom viewpoints** can be deleted, unless a diagram uses them: the server refuses and says how many diagrams do.
- **Domains** (business, application, technology) decide under which of the three ArchiMate tabs a viewpoint is offered. A viewpoint can sit under more than one. The **layer** is a single classification shown in the catalog.
- **Allowed objects** are the Enterprise Objects the viewpoint draws (see [Enterprise Objects](#enterprise-objects)).
- **Examples** are uploaded as an Archi `.archimate` file or as ArchiMate Exchange XML. Each file is validated first: a file with issues is refused, and the dialog lists the problems.

![The ArchiMate Viewpoint catalog](../assets/img/en/110_admin_archimate_viewpoints.png)

The [MCP server](../admin/mcp.md) exposes the same catalog to assistants through `list_viewpoints`.

## Enterprise Objects {#enterprise-objects}

An **Enterprise Object** is one element type the editor can draw. The registry holds two kinds:

- **Standard** objects are the element types of the Open Group exchange format. Their names are fixed. You can hide them. **Grouping** is locked: it cannot be edited and has no card mappings.
- **Custom** objects are added by an administrator with **New Architecture Object**. Each needs a key that is not an ArchiMate element name, a name, and optionally a description, icon, colour, layer and aspect (passive, behavior or active). A custom object is drawn as a generic box with its name.

Enterprise Objects cannot be deleted: hide them instead. A hidden object leaves the drawing palette and stays in the admin list.

**Card mappings** connect card types to objects. In **Admin → Metamodel → Architecture Studio → Card Mapping**, open a row with **Edit card mappings**, add a **Card type** and, optionally, one of its subtypes (**All subtypes** when none is chosen), and remove a mapping with its remove button. The link picker in the editor offers only the cards whose card type maps to the element. A locked object has no mapping control.

For the [Layered Dependency View](reports.md#layered-dependency-view), open **Edit card mappings**, choose **Default shape** beside the card type or subtype, select an object and click **Save default**. A single eligible object is used automatically. When several objects match, choosing a default keeps the other mappings available. If several objects match, saving **No default** leaves the card in standard notation until an administrator chooses a shape. An exact subtype mapping takes precedence over the all-subtypes mapping, including when its objects are hidden.


!!! note "Custom objects in an Exchange file"
    A custom Enterprise Object is saved to the Exchange file as a **Note** (a Label), so it comes back as a plain note with its name. Its type, icon and colour are not kept. See [Known limits](#known-limits).

## The mapping {#mapping}

The **mapping** says which ArchiMate concept a Turbo EA card type, subtype or relation type corresponds to. The editor reads it to decide which cards can be linked to which element. Card types and subtypes reach an element through their [Enterprise Object](#enterprise-objects) card mappings. Each relation type carries an ArchiMate relationship; a relation also carries a **direction flag** (when set, the ArchiMate relationship is drawn from the target card to the source card, for example "Organization *uses* Application" is an ArchiMate *Serving* from the application to the organization) and, for Access, an **access type**.

!!! note
    The table shows the preferred shapes on new installations. Upgrades preserve your existing mappings and preferences. In **Admin → Metamodel**, **Card Types** and **Architecture Studio → Card Mapping** share the same preferred shape for All or an individual subtype. See [ArchiMate Mapping](../admin/metamodel.md#archimate-mapping) for an example and [Type Color](../admin/metamodel.md#type-color) for the palette preview. Relation-type mappings are edited in **Admin → Metamodel → Relations**, in the relation type's edit dialog (see [ArchiMate Mapping](../admin/metamodel.md#archimate-mapping)). Use **Sync** to review a drawn relationship before linking it to inventory or creating a relation.

The element and relationship names are those of the Open Group exchange format. A subtype without its own mapping inherits the shape of its card type. The original alternatives remain available for linking, including `Assessment` for Value Gate, `Grouping` for Platform and `BusinessActor` for Organization. A card of a subtype can be linked to the elements mapped to its subtype and to those mapped to its card type.

### Card types and subtypes

| Card type | ArchiMate element |
|---|---|
| Objective | `Goal` |
| Objective › Business Goal | `Goal` |
| Objective › Value Gate | `Value` |
| Platform | `TechnologyService` |
| Platform › Digital | `ApplicationCollaboration` |
| Platform › Technical | `TechnologyService` |
| Initiative | `WorkPackage` |
| Organization | `Stakeholder` |
| Organization › Business Unit | `BusinessActor` |
| Organization › Customer | `BusinessActor` |
| Organization › Legal Entity | `BusinessActor` |
| Organization › Region | `Location` |
| Business Capability | `Capability` |
| Business Context | `BusinessService` |
| Business Context › Process | `BusinessProcess` |
| Business Context › Value Stream | `ValueStream` |
| Business Context › Customer Journey | `BusinessProcess` |
| Business Context › Business Product | `Product` |
| Business Context › ESG Capability | `Capability` |
| Business Process | `BusinessProcess` |
| Business Process › Process Category | `BusinessFunction` |
| Business Process › Process Group | `BusinessFunction` |
| Application | `ApplicationComponent` |
| Interface | `ApplicationInterface` |
| Data Object | `BusinessObject` |
| IT Component | `Node` |
| IT Component › Software | `SystemSoftware` |
| IT Component › Hardware | `Device` |
| IT Component › SaaS | `TechnologyService` |
| IT Component › PaaS | `TechnologyService` |
| IT Component › IaaS | `TechnologyService` |
| IT Component › Service | `TechnologyService` |
| IT Component › AI Model | `SystemSoftware` |
| Tech Category | `Grouping` |
| Provider | `BusinessActor` |

### Relation types

For an Access relationship, `crud` means the access type follows the relation's own Create/Read/Update/Delete flags: reading only gives Read, any create, update or delete gives Write, both give Read/Write, and none gives plain Access. Relations "succeeds" exist for every card type that has them and map to Association, except the Business Context one, which has its own row in the table.

| Relation | ArchiMate relationship | Note |
|---|---|---|
| Objective → Business Capability, *improves* | `Association` | — |
| Platform → Objective, *supports* | `Influence` | — |
| Platform → Application, *runs* | `Aggregation` | — |
| Platform → IT Component, *implements* | `Aggregation` | — |
| Initiative → Objective, *supports* | `Influence` | — |
| Initiative → Platform, *affects* | `Association` | — |
| Initiative → Business Capability, *improves* | `Association` | — |
| Initiative → Application, *affects* | `Association` | — |
| Initiative → Interface, *affects* | `Association` | — |
| Initiative → Data Object, *affects* | `Association` | — |
| Initiative → IT Component, *affects* | `Association` | — |
| Organization → Objective, *owns* | `Association` | — |
| Organization → Initiative, *owns* | `Assignment` | — |
| Organization → Business Context, *owns* | `Association` | — |
| Organization → Application, *uses* | `Serving` | drawn from the target to the source |
| Organization → IT Component, *owns* | `Association` | — |
| Application → Business Capability, *supports* | `Realization` | — |
| Application → Business Context, *supports* | `Association` | — |
| Application → Interface, *provides / consumes* | `Association` | — |
| Application → Data Object, *CRUD* | `Access` | access type from the CRUD flags |
| Application → IT Component, *uses* | `Serving` | drawn from the target to the source |
| IT Component → Tech Category, *belongs to* | `Aggregation` | drawn from the target to the source |
| IT Component → Platform, *implements* | `Aggregation` | drawn from the target to the source |
| Interface → Data Object, *transfers* | `Association` | — |
| Interface → IT Component, *uses* | `Association` | — |
| Provider → Initiative, *supports* | `Association` | — |
| Provider → Application, *offers* | `Association` | — |
| Provider → IT Component, *offers* | `Association` | — |
| Business Context → Business Capability, *is associated with* | `Association` | — |
| Business Process → Business Capability, *supports* | `Realization` | — |
| Business Process → Application, *is supported by* | `Serving` | drawn from the target to the source |
| Business Process → Data Object, *uses* | `Access` | access type from the CRUD flags |
| Business Process → IT Component, *uses* | `Serving` | drawn from the target to the source |
| Business Process → Business Process, *depends on* | `Association` | — |
| Business Process → Business Process, *calls* | `Triggering` | — |
| Business Process → Organization, *is owned by* | `Assignment` | drawn from the target to the source |
| Business Process → Initiative, *is affected by* | `Association` | — |
| Business Process → Objective, *supports* | `Influence` | — |
| Business Process → Business Context, *realizes* | `Realization` | — |
| Objective → Business Context, *is goal for* | `Association` | — |
| Data Object → Data Object, *relates to* | `Association` | — |
| Business Context → Business Context, *succeeds* | `Triggering` | drawn from the target to the source |

Right-click a connector and choose **Straight** or **Orthogonal**. The connector keeps its routing when you move a node and when you save and reopen the diagram.

## The Exchange file {#exchange-file}

The toolbar offers **Export as Exchange file** and **Import an Exchange file**, plus **Export as SVG** for a picture.

- **Export** downloads the diagram as an ArchiMate Model Exchange File (`.xml`, format 3.1).
- **Import** replaces everything in the open diagram, after a confirmation (**Replace the diagram?**). Diagrams made with other tools (such as Archi) can be read if they follow the Open Group format.
- Native ArchiMate Exchange XML can be at most **10 MiB** (10,485,760 UTF-8 bytes) across all views in the file. Import, validation, sync preview and sync apply use the same limit. Files with a DOCTYPE or entity declaration are refused.
- [DrawIO diagrams](diagrams.md) use a different format, even when you select ArchiMate notation.

**What is not preserved on import:**

- **Folders** (the `organizations` section): they are dropped, and the editor tells you so.
- **Notes, groups and plain connections** from other tools: labels and containers without an element behind them, and connections without a relationship, are ignored.
- **Property types other than string**: every property definition is read as a string.
- **Other languages of a name**: only one name per element, relationship and view is kept.
- Other tools may ignore Turbo EA's per-occurrence text settings, local names and relationship label positions. Turbo EA preserves them in its own Exchange files.

## Check the model

The **Check the model** button in the toolbar sends the current diagram to the server, which validates it against the Open Group exchange rules and lists every problem it finds (at most 100). Each message has a code; the `…` stands for the name or identifier concerned:

| Code | Message |
|---|---|
| `too_large` | The model exceeds 10 MiB of UTF-8 XML. |
| `xml_invalid` | The model is not well-formed XML. |
| `dtd_forbidden` | DOCTYPE and entity declarations are not allowed. |
| `wrong_root` | The root element is not an ArchiMate model. |
| `missing_identifier` | An element, relationship or diagram node has no identifier. |
| `unknown_element_type` | Unknown element type: … |
| `unknown_relationship_type` | Unknown relationship type: … |
| `unknown_access_type` | Unknown access type on … |
| `duplicate_identifier` | Duplicate identifier: … |
| `dangling_source` | The relationship … starts from something that does not exist. |
| `dangling_target` | The relationship … ends on something that does not exist. |
| `relationship_not_allowed` | ArchiMate does not allow the relationship …: either between these two elements, or from a relationship to itself. |
| `dangling_element_ref` | The diagram node … shows an element that does not exist. |
| `dangling_relationship_ref` | The diagram connection … shows a relationship that does not exist. |
| `connection_endpoint_mismatch` | The diagram connection … does not join the nodes of its relationship. |

The relationship check also refuses a relationship that points at another relationship unless it is an Association, Aggregation or Composition. If there is nothing to report, the dialog says **No problems found.**

## Keyboard shortcuts

Press **Keyboard shortcuts** in the toolbar for the list. Click the canvas first so it has the focus.

| Action | Shortcut |
|--------|----------|
| Undo | `Ctrl+Z` |
| Redo | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Copy | `Ctrl+C` |
| Paste | `Ctrl+V` |
| Delete | `Delete` / `Backspace` |
| Rename | `F2` / `Enter` |
| Select all | `Ctrl+A` |
| Zoom in | `Ctrl++` |
| Zoom out | `Ctrl+-` |
| Fit to screen | `Ctrl+0` |

On the palette, `Enter` or `Space` on a focused entry drops that element.

## Known limits {#known-limits}

- **One view is edited per file.** If an imported file holds several views, the first is edited and the others are kept untouched when you save.
- **Relationships between relationships** (an Association, Aggregation or Composition that points at another relationship) are read and written, and the checker accepts them, but they are not drawn.
- **Drawing a relationship needs the mouse.** The keyboard can drop elements, but not connect them.
- **Keyboard drops stack.** Every element dropped with `Enter` or `Space` lands at the centre of the visible area, so successive drops overlap until you move them.
- **No publishing yet.** ArchiMate diagrams cannot be published or embedded, and you can open them from **Diagrams**, Architecture Studio or a linked card.
- **Junctions have no label.** An And or Or junction is a bare dot.
- Administrators edit [relation-type mappings](#mapping) in the metamodel. Folders are dropped on import (see [The Exchange file](#exchange-file)), and a custom Enterprise Object is saved as a plain note (see [Enterprise Objects](#enterprise-objects)).

---

ArchiMate® is a registered trademark of The Open Group. Turbo EA draws the ArchiMate notation and is not certified by The Open Group.
