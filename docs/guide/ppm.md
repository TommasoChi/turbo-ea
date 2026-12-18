# Project Master List (PML)

Open **Project Management → Project List** from the main navigation to track Initiative cards, budgets, risks, tasks and timelines. This opens the existing Project Master List workspace, combining status reports, financial tracking and Gantt views.

The home page has two tabs: **Building cost**, the first and the one it opens on, and **Portfolio**, the board of initiatives. A link to `/ppm` with no tab, or with a tab it does not know, opens Building cost; the Portfolio board is at `/ppm?tab=portfolio`.

!!! note
    The PML module can be enabled or disabled by an administrator in [Settings](../admin/settings.md). When disabled, PML navigation and features are hidden.

## Building cost {: #build-cost }

![PML Building cost report](../assets/img/en/107_ppm_build_cost.png)

**Building cost** shows what the initiative portfolio costs, split by Provider, with the ERP amount booked against it. It is the same report as the **Building cost** entry in the **Reports** menu, which opens it at `/reports/build-cost` (the entry is hidden when PML is off). The **Running costs** report in the same menu covers Applications and IT Components only; the two do not match on purpose, because Building cost reports by initiative.

The report lists **only the initiatives whose costs you can see**, and only active ones: an archived initiative is not counted. Each initiative counts its **own** lines only. A parent initiative does not add up the initiatives beneath it, and the page says so under the tiles. Every total is the sum of the initiatives the report lists. If you can see no initiative's costs, the report shows *No initiatives to report on.* and says nothing about access.

### Toolbar

- **All cards** — narrows the report to the initiatives you pick. Their child initiatives are included too.
- **Time Travel** — the fiscal year, with the current one selected at first. It offers the years that have lines (see [Fiscal years](#build-cost-fiscal-years)).
- **Filters** — the Initiative's fields and related cards, as on the Portfolio board, with **Include sub-cards**. Tags are not offered. The filters are applied by the server, so a figure and the list it adds up always agree.

Use the title bar to print the report or save it as a saved report.

### Fiscal years {: #build-cost-fiscal-years }

Each line belongs to the year it is dated in: a budget line to its fiscal year, a cost line, and its ERP amount, to its date. An initiative counts in the chosen year when it has any line in that year. Budget and cost are never mixed across years in one figure. Fiscal years start in the month set in [Settings](../admin/settings.md#fiscal-year-start).

- **Undated cost items** belong to no year. Their total is shown in a note, *Undated cost items: …, outside every fiscal year*.
- **The forecast year** (the current fiscal year + 1) is offered too. Cost and ERP show zero there, and a note says so.

### Provider narrowing

The **Provider** filter narrows the lines, not only the initiatives. With a Provider picked, the report keeps the initiatives linked to it and counts only that Provider's lines, so the total reads *how much goes to this Provider*. Each cost item has an **effective Provider**: its own Provider, or else the Provider of its budget line, which is the parent Provider.

- A budget line counts when its Provider is one of the picked Providers.
- A cost line and its ERP amount count when the Provider of their budget line, or their effective Provider, is one of the picked Providers.

So with a **parent** Provider picked, its budget lines count, and so do the cost lines of that Provider and of its children. With a **child** Provider picked, the cost lines of that Provider count, but no budget line does, because budget is held by the parent Provider. In that case a note on the page says so: the child Provider reads with no budget, and Budget used and Initiatives over budget then read with no budget. A Provider you cannot read is shown as *Unspecified* and matches nothing. Every other filter selects initiatives and keeps all of their lines.

### KPI tiles

| Tile | Meaning |
|------|---------|
| **Initiatives** | The number of initiatives in the report |
| **Budget allocated** | Budget lines of the year |
| **Total cost allocated** | Actual cost of the cost lines |
| **Total ERP** | ERP amounts of the cost lines dated in the year |
| **Budget used** | Cost ÷ budget, as a percentage. With a budget of 0 it reads *n/a* |
| **Remaining budget** | Budget − cost |
| **Initiatives over budget** | Initiatives whose cost is greater than their budget. With a budget of 0, an initiative with any cost counts as over budget |

A second row gives an **earned value estimate** for the whole portfolio: **CPI**, **EAC** and **Variance at completion**, with the same formulas as an initiative's Budget & Costs tab. Each tile has an **(i)** with the formula, a worked example and the number of initiatives left out. The portfolio CPI is the sum of earned value divided by the sum of cost, over the initiatives that have a Completion (0% included), a cost and a budget; EAC and Variance at completion use the budget of those same initiatives. The row covers the initiatives in the report that have at least one counted line in any year, and uses lifetime totals, so it does not follow the fiscal year. Each initiative counts its own lines only, so a programme's CPI here can differ from the one on its page. With nothing to compute, or a CPI of 0, a tile reads *n/a*.

### Charts

The **Charts** view has three charts. Each chart's subtitle names the question it answers.

- **Where does the cost go, by parent Provider** (donut) — the total cost, split by the Provider of the budget line. A cost with no Provider, and a Provider you cannot read, go to *Unspecified*, so the slices add up to the total cost.
- **Which Providers receive the money** (bars, sorted) — the total cost each effective Provider receives. The six largest Providers are shown, and the rest are grouped as *Other*.
- **Budget vs Cost vs ERP per initiative** (bars, full width) — the ten initiatives with the highest cost, with their budget, cost and ERP amounts side by side.

Click an entry in a chart's legend to hide or show its series; the totals follow the series that are shown.

Click a slice of a donut, a bar of the Providers chart or a bar of the initiatives chart to narrow the [initiative list](#build-cost-list) below to the initiatives behind it.

**Credit notes.** A cost line's actual cost may be negative. The tiles and bars use the net amounts. A donut leaves out every slice whose net is zero or below, and a note under it lists those slices with their amounts.

### Radar view {: #build-cost-radar }

Next to **Charts**, the **Radar view** shows the same report as two radars, one above the other. **Table** opens the [Table view](#build-cost-table). Each spoke is one value of the field you pick, and the outer ring is the scale.

![Building cost Radar view](../assets/img/en/108_ppm_build_cost_radar.png)

**Where does the money go** (the first radar) compares the spokes by the measure you choose:

- **Radial axes** — the spokes. Pick an Initiative field with single values, **Provider** or **Organization**.
- **Measure** — the number of initiatives, the **Budget**, the **Cost** or the **ERP** amount.
- **Series** — the coloured polygons. Pick **Category** or a select field, or a text calculated field, of the budget and cost lines. Each series is stacked on its spoke. Click an entry in the legend to hide or show it; the spokes follow the visible series.
- **Scale** — **Total** (the measure summed over all spokes) or **Subtotal** (the largest spoke).

**How it is distributed** (the second radar) uses the same measure and the same stacked polygons, with its own series:

- **Radial axes** and **Measure** — shared with the first radar: changing one in either radar changes it in both.
- **Series** — the coloured polygons. Pick one of the fields offered for the spokes (the same list as Radial axes).
- **Scale** — its own, **Total** or **Subtotal**.

Click an axis name, a polygon or a bar of a radar to narrow the [initiative list](#build-cost-list) below to the initiatives behind it.

Under each radar, **Min** and **Max** name the lowest and the highest spoke with their value, and the **spread** is the maximum divided by the minimum. Only spokes above zero are read; spokes at zero or below are listed under the radar. When no spoke is above zero, the spread reads *n/a*.

**Counting rules**

- **Provider** spokes use each line's Provider, as in the Provider narrowing above: a budget line counts on its own Provider, and a cost line and its ERP amount on their effective Provider. Nothing is counted twice, so the spokes add up to the measure.
- **Organization** spokes put each initiative under one Organization, the first one it is related to.
- **Number of initiatives** counts an initiative once in each series where it has a line. An initiative with lines in two series counts in both, so the stacked total can be higher than the number of initiatives.
- A cost line takes the values of its budget line, and its ERP amount takes the values of its cost line. A cost-item series puts the budget lines in *Unspecified*.

If there are fewer than three spokes, a radar cannot be drawn, so grouped bars replace it, with the same legend and the same Min and Max.

The view and the selectors of the two radars are saved with the report, so a saved report reopens in the same view. A field that no longer exists falls back to its default. The legend selection is not saved.

### Initiative list {: #build-cost-list }

Below the charts and the radars, a list shows the initiatives of the report with their **Budget**, **Cost** and **ERP** for the year and their dates. The name links to the card. Click an element of a chart or a radar to filter the list: a chip names the selection, and its **×** clears it. Click the same element again, or change the view, to clear it too. The selection is not saved with the report.

### Table view {: #build-cost-table }

**Table** lists the initiatives of the report, one per row, with **Name**, **ID** and every field of the Initiative card type, in the order of the card page. Cost fields appear only if you may see costs. The table scrolls sideways. The view is saved with the report, and **Reset** returns to Charts.

!!! tip
    A project's plan (work packages, milestones, tasks and dependencies, with their external references), status reports, risks and task comments can also be read and maintained from an AI assistant through the [MCP server](../admin/mcp.md#available-capabilities), with the same `ppm.view` / `ppm.manage` permissions. Every change is previewed first; work packages, tasks, reports and risks are deleted here only.

## Portfolio Dashboard

![PML Portfolio Dashboard](../assets/img/en/40_ppm_portfolio.png)

The **Portfolio** tab (`/ppm?tab=portfolio`) is the main board of PML. It provides:

- **KPI Bar** — The number of initiatives, their total budget (where costs are shown to you) and how many are On Track, At Risk and Off Track on schedule. The figures follow the board: the search, the subtype pick and the **Filters** section narrow them to the initiatives you are looking at
- **Gantt Overview** — Quarterly **Plan** and **Actual** tracks with exact dates and health indicators. A single date appears as a marker. The public portfolio shows the **Plan** track.
- **Dates column** — Next to each initiative, a **Plan** line with its quarters and an **Actual** line with its actual start and end dates, each led by a dot in the colour of its Gantt bar. The **Actual** line appears only when the initiative has actual dates and they are shown to you. The **PM** column sits on the right, before **Report**.

### Grouping & Filtering

Use the toolbar to:

- **Group by** any related card type (e.g., Organization, Platform) to see initiatives grouped by business unit or technology platform. An initiative related to several cards of that type — say two Applications — is listed in each of their groups, and counts in each group's totals; the KPI bar still counts it once
- **Group by** an Initiative subtype (e.g., Program), listed in a second section of the same menu, to see each program with every initiative beneath it (see below)
- **Filter by subtype** (Idea, Program, Project, Epic)
- **Search** by initiative name
- **Show hierarchy** to nest the initiatives of each group under their parent Initiative (see below)
- **Sub-group by subtype** to split each group by subtype (see below)

These settings are kept in the URL, so refreshing the page retains your current view, and a link you share opens the same board. The board also remembers its search, grouping, subtype, hierarchy settings and filters in your browser and restores them when you come back — from **Project Master List**, or with the back arrow after opening an initiative. A link that carries settings of its own opens with those, and they become the remembered ones. The **Reset to defaults** icon in the title bar returns the board to its defaults.

#### The Filters section

Below the toolbar sits a **Filters** section, folded the first time you open the board so the board stays in view, and afterwards the way you last left it; while it is folded, a chip on its header shows how many filters are active. Unfold it to narrow the board, with the same filters as the reports:

- **Related cards** — keep the initiatives linked to the cards you pick, for example an Organization or an Application. **Include sub-cards** also keeps the initiatives linked to the cards beneath a picked card in its hierarchy
- **Tags** — keep the initiatives carrying the tags you pick
- **Fields** — keep the initiatives whose own fields (the Initiative type's attributes) match the values you pick. Fields of a section an administrator marked **Hidden from filters** are not shown, but the **Add filter** chip at the end of the row lists them, searchable by field or section name; an added field has a **×** button that removes it and its values. **Add filter** also offers text, number and date fields — a code that contains some text, a budget between two amounts, a date range — and cost fields to people who may see costs (see [Adding fields to filter on](reports.md#add-filter))
- **Stakeholders** — keep the initiatives where a stakeholder role is held by one of the people you pick (one select per role; **(empty)** keeps the initiatives where nobody holds the role). It is shown only to people allowed to see who is assigned to a card and reads today's assignments (see [Filtering by stakeholders](reports.md#stakeholder-filter)). A board link carrying a Stakeholders filter shows every initiative to a reader without that permission: the filter is ignored for them

Active filters are kept in the URL and remembered with the rest of the board, so a link you share opens the same board, and they are listed in the parameter line of a print or export. The fields you added travel in the link and are remembered too. **Clear all** empties the values in the Filters section, keeps the fields you added and leaves the rest of the toolbar as it is; **Reset to defaults** also removes the added fields.

#### Showing the Initiative hierarchy

When some initiatives on the board have a parent Initiative that is on the board too, the toolbar offers **Show hierarchy**. Switched on, each group lists its initiatives as a tree: a child sits indented under its parent, the chevron before a parent's name folds or unfolds its subtree, and every row shows its subtype, so the role of each level (for example Program → Project → Epic) stays visible. **Display depth** limits the tree to its first levels (*Level 1*, *Level 2*, … or *All levels*).

The grouping stays primary: the hierarchy nests **inside each group**, so a child whose parent belongs to another group is shown as a top-level row of its own group. The filters apply first and the tree shows what remains: when the search or the subtype filter leaves a parent out, its children move up to the top level rather than the parent being kept as context.

![PML Portfolio with the hierarchy shown](../assets/img/en/101_ppm_portfolio_hierarchy.png)

#### Sub-grouping by subtype

**Sub-group by subtype** splits every group into one sub-group per subtype, in the order the subtypes are defined on the Initiative type, with the initiatives that have no subtype last. Each sub-group has its own header, collapses on its own and carries its own totals row; the group's totals still cover all of its initiatives. The switch is unavailable while the hierarchy is shown, because the tree already spans the subtypes.

#### Grouping by an Initiative subtype

The **Group by** menu has two sections: **Related card types** and **Initiative subtypes**, the subtypes defined on the Initiative type. Picking a subtype — say **Program** — shows one group per Program initiative. The program names its group and is its **header only, never a row**; the group holds **every initiative beneath it, at any depth** and whatever its subtype, so a program nested under another program is a row in the top-most program's group.

The group's bottom line takes the place of the totals row: labelled with the subtype, it shows the program's **own** budget, actuals and dates, or — where it has none of its own — the figures **derived** from the initiatives beneath it, drawn outlined, dashed and italic as described under *Rolling figures up to parent initiatives*. Initiatives with no program above them are listed under **Ungrouped**. An initiative in between that you cannot see, that is archived or that a portal does not publish **breaks the chain**: what sits beneath it is no longer grouped under the program above. **Show hierarchy** appears only when something nests below a program's direct children, and the subtype filter does not offer the grouping subtype, because its initiatives are headers rather than rows.

#### Rolling figures up to parent initiatives

Each initiative shows its own figures whenever it has any: a parent's CapEx and OpEx bars cover the budget and cost lines recorded on the parent, and its Gantt bar its own start and end dates. A parent with **no budget lines of its own** shows the budget of the initiatives beneath it instead, and a parent with **no cost lines of its own** their actuals; either way the bar is drawn **outlined** with italic figures, and its tooltip says which half comes from beneath. A parent with **neither a start nor an end date** spans from the earliest start to the latest end beneath it, drawn as a **dashed** bar with italic quarters. A tooltip on each says how many initiatives it covers. The three rules are independent — a program that holds the budget while its projects record the spend shows its own budget against their actuals, and a program may carry its own dates and still show its projects' costs — and recording one budget line, one cost line or one date on the parent switches that part back to its own figures. Only the initiatives you can see count, and on a portal only those the portal publishes. The group totals and the KPI bar keep adding up recorded lines only, so every figure is counted once.

The derived figures exist only on the PML board and on the initiative's own **Overview** and **Budget & Costs** tabs. To carry a rolled-up total into the Inventory, reports or a portal, define a calculated field that adds each level's own budget to its children's totals — see [Rolling PML figures up the Initiative hierarchy](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). A PML change on a child re-runs the calculations of every Initiative above it, so the parent's total moves straight away.

### Printing & exporting

The portfolio offers the same title-bar actions as the reports:

- **Print / Save as PDF** — the printer icon prints the portfolio the way it looks on screen. The tab strip, the filter toolbar and hover popovers are dropped, the active grouping / subtype / search and the filters of the Filters section are printed as a compact parameter line, and the timeline grid is unclipped so every column fits the page instead of being cut off at the scroll edge. When the hierarchy or the sub-grouping is switched on, the parameter line names it too, with the display depth.
- **Export to PowerPoint (.pptx)** — from the **⋮** menu. The first slide carries the title, the generation timestamp and the active filters together with the portfolio at presentation quality; long portfolios continue onto further slides, split only between initiatives — never through a row, a group header or a totals line.
- **Export to Excel (.xlsx)** — also from the **⋮** menu. One row per initiative with its group, subtype, project manager, start and end dates, the three health ratings, CapEx / OpEx planned vs. actual, and the date of the latest status report. The rows follow the order on screen; while the hierarchy is shown, a **Parent** column names each initiative's parent. Three columns, **Budget from**, **Costs from** and **Dates from**, say whether a row's budget, actuals and dates are its own or the total of the initiatives beneath it. When the board is grouped by an Initiative subtype, the grouping initiative is the **first row of its group**, with the figures its bottom line shows.

## Initiative Detail View

**Actual Start** and **Actual End** are built-in Initiative date fields. You can edit or clear their values on the card. In the Metamodel, administrators can change their labels and placement. The field definitions are protected from deletion.

Click any initiative to open its detail page with seven tabs:

### Overview Tab

![PML Initiative Overview](../assets/img/en/41_ppm_overview.png)

The overview shows a summary of the initiative's health and financials, in one column in this order:

- **Description** — Shown when the initiative has one
- **Timeline** — Planned and actual dates and two tracks on the same quarterly scale, with the **Completion** ring next to the dates
- **Health Summary** — The report date, the schedule, cost and scope indicators and three texts (summary, accomplishments, next steps) from the latest status report, subject to visibility permissions. **Manage** opens the status report editor for a new report
- **Risk Management** — The active risks (open and mitigating): tiles, a donut by score band whose legend you click to hide or show a band, a chart by status and a compact heat map. **Manage** opens the **Manage** popup on its **Risks** tab
- **Financials** — Budget vs. cost for Total, CapEx and OpEx, with the variance (cost minus budget: green below budget, amber above); shown to readers who may see costs

The **Manage** buttons need the PML manage permission and edit rights on the card. The back arrow of the page, in the header and on a phone, returns to the **Portfolio** tab.

- **Figures from beneath** — When the initiative has no budget lines of its own, its total budget, its budget bars and the variance show the budget of the initiatives beneath it instead: in italic, marked with a ↳ arrow, with the budget track outlined and a tooltip saying how many initiatives they cover. When it has no cost lines of its own, its actuals come from beneath the same way, with the spend bars outlined. The two sides are decided separately, and recording a first line of its own switches that side back to the initiative's own figures.
- **Beneath this initiative** — When the initiative has initiatives beneath it, a line under the budget bars names how many there are, their summed budget and actual spend, and the span of their dates. It is shown beside the initiative's own figures and never added to them. When both the budget and the actuals already come from beneath, the line keeps only the count and the date span.

### Status Reports Tab

![PML Status Reports](../assets/img/en/42_ppm_status_reports.png)

Monthly status reports track project health over time. Each report includes:

| Field | Description |
|-------|-------------|
| **Report Date** | The reporting period date |
| **Schedule Health** | On Track, At Risk, or Off Track |
| **Cost Health** | On Track, At Risk, or Off Track |
| **Scope Health** | On Track, At Risk, or Off Track |
| **Summary** | Executive summary of current status |
| **Accomplishments** | What was achieved this period |
| **Next Steps** | Planned activities for the next period |

Each of the three texts is limited to 250 characters. The editor shows a counter and refuses more.

### Budget & Costs Tab

![PML Budget and Costs](../assets/img/en/43_ppm_budget_costs.png)

**Planned Budget** shows each budget line with its **FY**, **Category** (CapEx or OpEx) and **Provider** columns. The tables scroll sideways when they are wider than the page. Expand a budget line to see its **Cost Items**, then expand a Cost Item to see its **Actual Invoiced** entries. Fiscal years follow the start month configured in [Settings](../admin/settings.md#fiscal-year-start).

Enter budget, cost, ERP and invoice amounts excluding VAT. A cost line holds a **Planned**, an **Actual** and an **ERP** amount, each in its own column. Use Actual Invoiced to track invoices already issued.

- The budget, cost item and invoice tables offer create, edit and delete only.
- Add a Cost Item from its budget line. Older rows without a budget are listed under **Costs without a budget**.
- Record invoices from a Cost Item with the invoice date, document reference and amount excluding VAT. If one invoice covers more than one Cost Item, record the relevant amount under each item.
- Each Cost Item shows its actual cost, total invoiced and the amount remaining to invoice. The remaining amount is actual cost minus invoiced amount and can be negative. A budget adds up its linked Cost Items. Fiscal-year and category subtotals group budget lines.
- The budget, actual cost and charts use the amounts recorded in Planned Budget and Cost Items. Recording an invoice changes the invoicing figures while those budget and cost amounts stay the same.

If your administrator configured a Provider on the budget, it appears in the **Provider** column and a Cost Item inherits it and can select an allowed direct child. The field is not repeated among the additional fields. Additional fields, including calculated ones, follow the settings for the corresponding row type. See [Configure Budget & Costs](../admin/settings.md#pml-budget-costs).

When an initiative has no budget lines or no Cost Items of its own, the corresponding figures can come from visible initiatives beneath it. Budget and cost fallbacks are independent. These read-only rows show a dash for linked costs and invoicing.

Budget and cost totals automatically roll up to the Initiative card's `costBudget`, `costActual` and `costErp` (**Cost ERP**) attributes. When PML cost lines exist, these card fields are marked as auto-computed and become read-only in the card detail view.

#### Totals

A strip at the top of the tab sums up the initiative's money over its whole life:

- **Total Budget** and **Total Cost** — the amounts recorded in Planned Budget and Cost Items. Click **Total Budget** to see Budget, Cost and Variance split by **CapEx** and **OpEx**.
- **Variance** — cost minus budget, with its percentage of the budget. It is green while cost is below budget and amber above it. The Overview and the Initiative Report show the same figure.
- **Total Invoiced** and **Remaining to Invoice** — what has been invoiced, and the cost not invoiced yet, each as a percentage of Total Cost. They count every Cost Item, including the Costs without a budget, so they can be higher than the Planned Budget footer.

A second row gives an **earned value estimate**, built from the initiative's Completion (its work packages) and the totals above. Each tile has an **(i)** with the formula and a worked example from the initiative's own figures:

- **EV** (earned value) = Completion × Budget
- **CPI** (cost performance) = EV ÷ Cost. Below 1 the spending is ahead of the work done; above 1 it is behind.
- **EAC** (estimate at completion) = Budget ÷ CPI
- **Variance at completion** = EAC − Budget. Positive means an expected overrun (amber), negative an expected saving (green). It has the same sign as Variance; classic earned value management writes it the other way round.

These are estimates: Completion is not an accounting value, and they use lifetime totals, so they do not follow the fiscal year. With no work packages, no cost or no budget the tiles show **n/a**.

#### Cost by Provider

Under the strip, three charts show where the money goes:

- **Where does the cost go, by parent Provider** — a donut of Total Cost by the budget line's Provider. The six largest have their own slice, the rest are grouped as **Other**; the centre shows the total of the visible slices.
- **Which Providers receive the money** — bars of Total Cost by the Provider of each Cost Item (the child Provider when one is selected), coloured like their parent Provider in the donut. The ten largest have their own bar.
- **Are we invoiced as we spend?** — a **Cost** bar and an **Invoiced** bar, each stacked by Provider, against a dashed line at the Total Budget. An invoice counts for its Cost Item's Provider.

Click a legend entry to hide or show that Provider; the totals follow what is shown. A cost with no Provider is shown as **Unspecified**, and a Provider you are not allowed to see as **Provider not visible**, without its name, so the charts still add up to Total Cost. A Provider whose net cost is zero or negative (for example after a credit note) is listed under the chart instead of drawn. When no Provider is configured for budgets, the first two charts are replaced by a note.

When the initiative has no Cost Items of its own and its cost comes from the initiatives beneath it, Total Invoiced and the three charts use their invoices and Providers too.

The strip and the charts also appear in the **Manage** popup that the card page opens on the costs.

### Risk Management Tab

![PML Risk Management](../assets/img/en/44_ppm_risk_management.png)

The risk register tracks the initiative's risks. Each risk has:

| Field | Description |
|-------|-------------|
| **Title** | Brief description of the risk |
| **Description** | The risk in full |
| **Probability** | Likelihood score (1–5) |
| **Impact** | Impact score (1–5) |
| **Risk Score** | Auto-calculated as probability × impact |
| **Status** | Open, Mitigating, Mitigated, Closed, or Accepted |
| **Mitigation** | Planned mitigation actions |
| **Owner** | User responsible for managing the risk |

A summary strip above the grid counts the **Total Risks**, the **Open** ones and the **High Risks**.

#### The risk grid

The risks are listed in a grid built like the [Inventory](inventory.md) and the [Risk Register](risks.md#register-grid). Text is never cut: each row shows the risk's title in bold with its **full description** beneath it, and the **full mitigation**, wrapping onto as many lines as they need. Web addresses in the description and the mitigation are clickable.

| Column | Shows |
|--------|-------|
| **Risk** | The title, with the description beneath it |
| **Risk Score** | The score as a coloured chip, with *probability × impact* beside it (for example **20** *4 × 5*) |
| **Status** | The status chip |
| **Owner** | The risk owner, or a dash |
| **Mitigation** | The planned mitigation, or a dash |
| *(buttons)* | **Edit** and **Delete** |

**Probability** and **Impact** are also available as separate columns; they are hidden by default — switch them on in the **Columns** tab of the filter panel.

- **Sort** — click a column header. Until you pick a sort of your own, the highest score comes first.
- **Filter a column** — use the header filters, as on the other grids.
- **Freeze a column** — click the pin on its header to keep it at the left edge while you scroll sideways; click it again to release it.
- **Reorder columns** — drag a column header.
- **Resize a column** — drag a header's right edge, or double-click it to fit the content; **Reset** → **Reset widths** in the **Columns** tab returns every column to its default width. A cell whose text is cut off shows all of it when you hover it; the **Risk**, **Owner** and **Mitigation** columns wrap instead.
- **Cell menu** — right-click a cell (long-press on a touch device) for the same cell menu as on the other grids.

#### Filter panel

The panel on the left has two tabs:

- **Filters**
    - **Search** — matches the title, description, mitigation and owner.
    - **Status** — tick one or more status chips.
    - **Risk Score** — the score bands **High** (15 or more), **Medium** (6 to 14) and **Low** (below 6).
    - **Owner** — the owners present in the list, plus **No owner**.
    - **Clear all filters** resets every filter at once.
- **Columns** — the **Column order** list (drag a row to move a column, use its pin to freeze it, **Reset order** to restore the default order) and the **Visible columns** list to show or hide columns, with **Select all** to show every column. The Risk column and the buttons are always shown. Once the visible columns differ from the default, **Reset** returns to it: every column except Probability and Impact.

The panel collapses to a narrow rail, which shows how many filters are active, and its edge can be dragged to resize it. On a phone the panel is a drawer, opened with the filter button in the toolbar.

#### Toolbar

The toolbar shows how many risks are listed and offers:

- **Group by** — group the rows by **Status**, **Owner** or **Score band**.
- **Export** — download the risks currently shown as an `.xlsx` (see below).
- **Import** — load risks from an `.xlsx` (see below).
- **Add Risk** — open the dialog to record a new risk.

The sort, frozen columns, column order, column widths, visible columns, panel width and grouping are remembered in your browser.

#### Exporting risks to Excel

**Export** downloads the risks the grid currently shows — after the panel's filters, in the grid's order — as an `.xlsx` with one row per risk and the columns **Risk ID**, **Risk Title**, **Description**, **Probability**, **Impact**, **Risk Score**, **Status**, **Owner** and **Mitigation**. The file is also a valid import file: export, edit in Excel, and import it again.

#### Importing risks from Excel {: #importing-risks }

**Import** loads an `.xlsx` to add or update the initiative's risks. **Download template** in the dialog gives a workbook with the right headers and an example row.

- A row with a **Risk ID** from an export **updates** that risk, and only the fields that changed.
- A row with **no Risk ID** **creates** a new risk.
- A Risk ID the initiative does not have, or one used twice in the file, **rejects** the row.
- Risks missing from the file are left alone: **the import never deletes**.

Before anything is written, a preview lists each row as **New**, **Update** (with the fields that change), **Unchanged** or **Rejected** (with the reason), and counts the warnings. Rejected rows are skipped; the button imports the other changes. A result then shows how many risks were created, updated and failed.

| Column | Rule |
|--------|------|
| **Risk Title** | Required |
| **Probability**, **Impact** | A whole number from 1 to 5. Blank means 3 on a new row and leaves the value unchanged on an update |
| **Status** | Open, Mitigating, Mitigated, Closed or Accepted. Blank means Open on a new row and leaves the status unchanged on an update |
| **Owner** | Matched by email, then by name. An owner that matches nobody, or several people, is a warning: the row still imports and the owner is left unchanged |
| **Description**, **Mitigation**, **Owner** | A blank cell clears the field on an update |
| **Risk Score**, any other column | Ignored — the score is always calculated |

Columns are recognised by their header in your language or in English. A column the file leaves out is left unchanged on every risk it updates.

### Tasks Tab

![PML Task Board](../assets/img/en/45_ppm_task_board.png)

The task manager supports both **Kanban board** and **list** views with four status columns:

- **To Do** — Tasks not yet started
- **In Progress** — Tasks currently being worked on
- **Done** — Completed tasks
- **Blocked** — Tasks that cannot proceed

Tasks can be filtered and grouped by Work Breakdown Structure (WBS) item. When grouped, every work package appears as a group — including one that holds no tasks yet, which shows a hint and an **Add Task** button that opens the task dialog with that package preselected. Milestones appear only once they hold a task. Drag and drop cards between columns to update status. Each task supports:

- A description, whose field in the task dialog grows as you type — up to 16 lines, then it scrolls
- Priority levels (Critical, High, Medium, Low)
- Assignee (with notification on assignment)
- Start and due dates
- Tags for categorization
- Comments for discussion
- An **external reference** (see below)

#### External reference {: #external-reference }

Teams often keep the project structure here and the detailed execution in another tool — Jira, Microsoft Planner, Azure DevOps or similar. A task or work package can point at the item that tracks it there: in its dialog, fill **External link** with the item's web address (it must start with `http://` or `https://`) and, optionally, **Display name** with a short label such as `PROJ-123`. A display name needs a link; to remove the reference, clear both fields (clearing the link alone also clears the name). While the link is valid, the button at the end of the field opens it in a new tab.

The reference is shown as a link that opens in a new tab: on a task's card on the board and in the **Reference** column of the [Gantt chart](#gantt-tab) — the display name when there is one, a link icon otherwise (hover it to see the address). Clicking it opens the item without opening the task.

The link opens the external item in a new tab. Turbo EA does not read or update that item. The link stays out of the printed [Initiative Report](#initiative-report) and web portals.

Display filters (view mode, WBS filter, group-by toggle) persist in the URL across page refreshes.

### Gantt Tab

![PML Gantt Chart](../assets/img/en/46_ppm_gantt.png)

The Gantt chart visualizes the project timeline with:

- **Work Packages (WBS)** — Hierarchical work breakdown structure items with start/end dates
- **Tasks** — Individual task bars linked to work packages
- **Milestones** — Key dates marked with diamond indicators
- **Progress Bars** — Visual completion percentage. A task has no percentage of its own: its fill follows its status — **To Do (0%)**, **In Progress (50%)**, **Done (100%)**. Click the percentage chip on a task to open a slider whose three stops are labelled with those statuses; choosing a stop changes the status, and dragging the fill on the task's bar does the same. A leaf work package has a free slider in 5% steps. Work packages that have child work packages **or tasks** show a read-only chip whose value is rolled up automatically from the subtree.
- **Quarterly Ticks** — Timeline grid for orientation

Interact with the Gantt chart using:

- **Click a column header** (Title, %, Responsible, Start Date, End Date or Reference) to sort the list by it: ascending on the first click, descending on the second, and back to the planned order on the third. An arrow next to the header shows the active sort. Items are sorted among their siblings, so a nested work package or task stays under its parent. Items with no responsible person, no date of their own or no external reference come last either way, and the **+** row stays at the bottom. Reference sorts by what the column shows: the display name, or the address when there is none. The choice is remembered in your browser. On a phone, where only Title and % are shown, only those two can be sorted
- **Click a link in the Reference column** to open the work package's or task's [external reference](#external-reference) in a new tab. The click opens neither the item's dialog nor a drag. The column is not shown on a phone
- **Drag** bars to reschedule items
- **Drag a row in the task list** to reorder it: drop it above or below another row to place it there, or onto a work package to move it inside, at the end. Dropped just below an open work package, it becomes that package's first item; dropped onto a task, it goes right after that task. Work packages always stay above the tasks that share their parent, so a task dropped next to a work package goes to the top of that parent's tasks. A milestone cannot hold other items. While the list is sorted by a column header, clear the sort first
- **Resize** bar edges to change duration (1-day granularity)
- **Right-click** for context menu (edit, add task, mark done, delete)
- **Today button** to scroll to the current date
- **View scale picker** — choose between Day, Week, Month, Quarter, and Year scales; the choice is remembered in your browser
- **Zoom in / Zoom out buttons** — step through the same five scales one notch at a time
- **Drag the dot on the right edge of one bar onto the dot on the left edge of another** to create a finish-to-start dependency arrow. Dependencies work between any combination of work packages and tasks. Cycles are rejected automatically. **Double-click an arrow** to remove it.
- **The + row** at the bottom of the list asks what to create — a work package, a milestone or a task — so a task typed there lands on the Tasks tab.

### Card Details Tab

The last tab shows the full card detail view, including all standard sections (description, lifecycle, attributes, relations, stakeholders, comments, history). In **Cost & Timeline**, **Timeline** comes first, with **Completion** next to the permitted Plan and Actual dates. **Budget** and **Actual Cost** sit side by side with one **Total budget** bar, for readers who may see costs. **Health Summary** and **Risk Management** follow, as on the Overview tab. See [Initiative Summary](card-details.md#initiative-summary-initiative-cards).

### Initiative Report

![PML Initiative Report](../assets/img/en/103_ppm_initiative_report.png)

The **Report** button in the initiative's header, next to the subtype chip (an icon on a phone), opens the **Initiative Report**: one read-only page that gathers what the tabs show, laid out like the other reports, with the initiative's name as its title and a back arrow to return to the initiative. The **Sections** chips in the toolbar show or hide each section; all are shown the first time, and your choice is remembered in your browser:

| Section | What it shows |
|---------|---------------|
| **Overview** | Tiles for **Total Budget**, **Total Cost**, **Variance** (cost minus budget) and **Completion**; the **Health Summary** with the three ratings of the latest status report in colour and in words, its report date and texts; the **Financials** bars for Total, CapEx and OpEx; the **Timeline** card with the visible planned and actual dates, subtype and initiative status; and the description. Figures taken from the initiatives beneath are marked, with a note explaining them |
| **Status Reports** | The latest report in full, with its ratings, then the earlier reports in a table of date, reporter and health ratings |
| **Budget & Costs** | The same totals strip as the tab (Total Budget, Total Cost, Variance, Total Invoiced, Remaining to Invoice and the earned value estimate) with the CapEx / OpEx table under it, and the three **Cost by Provider** charts with every legend entry shown; then the expanded **Planned Budget → Cost Items → Actual Invoiced** hierarchy with fiscal-year subtotals |
| **Risk Management** | Tiles for **Total Risks**, **Open** and **High Risks**; the **Risk heat map** of probability against impact, each cell coloured by score band and showing how many risks it holds, beside a **By status** count; then every risk with its score (and probability × impact), status, owner, full description and full mitigation, highest score first |
| **Tasks & Schedule** | A table of work packages, each with its tasks beneath it, then the tasks with no work package, alongside a timeline on a quarter scale: a bar for each work package filled to its completion, a bar for each task in its status colour, a diamond for a milestone (as on the Gantt chart), a dot for an item with only one date, and a line for today when it falls inside the range. Each row also shows its progress or status and its priority, and a legend explains the marks |

To print the report or save it as PDF, use the **Print / Save as PDF** button in the title bar, as on every report; it opens the browser's print dialog, or the print sheet in Safari on an iPhone or iPad, where you can also save as PDF. The page prints in landscape without the toolbar and the app's navigation, with its charts at print size, and a line under the title gives the subtype, initiative status, visible planned and actual dates and when the report was printed. A section with nothing recorded says so.

To take the report into a presentation, choose **Export to PowerPoint (.pptx)** from the **⋮** menu in the title bar. The deck opens with a title slide giving the initiative's name, the date it was generated and its subtype, status and start and end dates. Each section shown on the page follows on its own slide, headed by the section's name, as a picture of the section as you see it; a long section continues on further slides ("Budget & Costs — Page 2 / 3"), and a table that runs on repeats its header row. The deck follows the **Sections** chips: a section you have hidden, or one with nothing recorded, is left out. While the deck is built the menu button shows a spinner; if the export fails, a message says so and you can try again.

To hand out a **risk report**, show **Risk Management** only.

## Work Breakdown Structure (WBS)

The WBS provides a hierarchical decomposition of project scope:

- **Work Packages** — Logical groupings of tasks with start/end dates and completion tracking
- **Milestones** — Significant events or completion points
- **Hierarchy** — Parent-child relationships between WBS items
- **External reference** — An optional link to the item that tracks the work package in another tool such as Jira or Planner, with an optional display name; set in the work package's dialog and shown in the Gantt's Reference column. A link only, never synchronised; see [External reference](#external-reference)
- **Auto-completion** — Completion is calculated automatically from the tasks in a work package's subtree: each task counts as 0% (To Do, Blocked), 50% (In Progress) or 100% (Done), weighted by its duration in days (one day when a date is missing), then rolled up recursively to parent items. A work package with no tasks anywhere below it keeps the value typed by hand. The average of the top-level work packages is the initiative's overall progress — the number on the Overview tab, and the `ppm.completion` variable a [calculated field](../admin/calculations.md#ppm-data-on-initiative-cards) can show on the card and in a portal

## Card Detail Integration

When PML is enabled, **Initiative** cards display a **PML** tab as the last tab in the [card detail view](card-details.md). Clicking this tab navigates directly to the PML Initiative Detail View (Overview tab). This provides a quick entry point from any Initiative card to its full PML project page.

Conversely, the **Card Details** tab within the PML Initiative Detail View shows the standard card detail sections without the PML tab, avoiding circular navigation.

## Permissions

| Permission | Description |
|-----------|-------------|
| `ppm.view` | View the PML dashboard, Gantt chart, and initiative reports, and read Initiative cards. Granted to all roles by default |
| `ppm.manage` | Create and manage status reports, tasks, budgets, cost items, risks and WBS items, on the initiatives where the card permissions below also allow it. Granted to the Admin and PPM Manager roles |
| `reports.ppm_dashboard` | View the PML portfolio dashboard. Granted to all roles by default |

Two layers apply. The application permission opens a function; the card permission says on which initiatives it applies. A card you cannot read does not exist for you.

- **Manage** on status reports, risks, tasks and the Gantt needs `ppm.manage` **and** edit rights on the card (`inventory.edit` or a stakeholder role with **card.edit**).
- Costs (budget lines, cost items, invoices) are written with `ppm.manage` **and** cost edit rights on the card (`costs.edit` or a stakeholder role with **card.edit_costs**), and the costs must be viewable.
- A user without cost access (`costs.view`, or a stakeholder role with **card.view_costs**) sees **no amounts** on the initiative: rows, descriptions, years, Providers and dates stay, while amounts, totals, subtotals, roll-ups and calculated or numeric custom values are left out. The **Budget & Costs** tab is hidden, without a message, and the portfolio shows no figures. The Building cost report lists only initiatives whose costs you can see.
- The invoice routes answer "not found" (404) to a user without cost access.
- Moderating (editing or deleting) other people's comments needs edit rights on the card.
- The Manage buttons on the initiative follow these rights, and the cost **Manage** button on the card page needs `ppm.manage` and cost edit rights: a user who only views costs does not see it.

| Function | Permissions required |
|---|---|
| See the card (general data) | `card.view` |
| See the costs of the card | `card.view` + `view_costs` |
| See PML without costs (status reports, risks, tasks, Gantt) | `card.view` + `ppm.view` |
| See PML costs (budget, cost items, invoices, amounts) | `card.view` + `view_costs` + `ppm.view` |
| Edit card data | `card.view` + `card.edit` |
| Edit PML without costs | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Edit PML costs | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Building cost report | `ppm.view`; lists only cards with `card.view` + `view_costs` |
| Open the PML pages | `ppm.view` |

`view_costs` is `costs.view` or **card.view_costs**; `edit_costs` is `costs.edit` or **card.edit_costs**. For Applications and IT Components the yearly cost items are edited with `card.view` + `view_costs` + `edit_costs`, with no PML permission.

The **Cost Controller** stakeholder role reads the initiative and its status reports, risks and Gantt and edits only the costs; give its holders the **PPM Manager** application role. A Responsible or IT Project Manager keeps managing the initiative and its costs. **On Cost** in the protected Timeline also requires cost visibility.
