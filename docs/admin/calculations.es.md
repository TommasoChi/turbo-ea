# Cálculos

La función de **Cálculos** (**Administrador > Metamodelo > pestaña Cálculos**) le permite definir **fórmulas que calculan automáticamente valores de campos** cuando se guardan las fichas. Esto es muy útil para derivar métricas, puntuaciones y agregaciones a partir de sus datos de arquitectura.

## Cómo Funciona

1. Un administrador define una fórmula dirigida a un tipo de ficha y campo específicos
2. Cuando se crea o actualiza cualquier ficha de ese tipo, la fórmula se ejecuta automáticamente
3. El resultado se escribe en el campo objetivo
4. El campo objetivo se marca como **solo lectura** en la página de detalle de la ficha (los usuarios ven una insignia «calculado»), salvo que el cálculo sea una regla [*Rellenar solo si está vacío*](#fill-only-when-empty)

## Creación de un Cálculo

![El editor de cálculos](../assets/img/es/83_admin_editor_calculo.png)

Haga clic en **+ Nuevo Cálculo** y configure:

| Campo | Descripción |
|-------|-------------|
| **Nombre** | Nombre descriptivo para el cálculo |
| **Tipo Objetivo** | El tipo de ficha al que se aplica este cálculo |
| **Campo Objetivo** | El campo donde se almacena el resultado. Puede ser un campo de número, coste, porcentaje, texto, selección única o booleano del tipo objetivo (véase [Qué puede tener como objetivo un cálculo](#what-a-calculation-can-target)) |
| **Fórmula** | La expresión a evaluar (consulte la sintaxis a continuación) |
| **Orden de Ejecución** | Orden de ejecución cuando existen múltiples cálculos para el mismo tipo (el menor se ejecuta primero) |
| **Activo** | Habilitar o deshabilitar el cálculo |
| **Rellenar solo si está vacío** | Escribe el resultado solo mientras el campo objetivo esté vacío, y nunca lo modifica después. Véase [Rellenar solo si está vacío](#fill-only-when-empty) |
| **Tratar los números vacíos como cero** | Un campo numérico vacío se evalúa como `0` en lugar de fallar (consulte [Gestión de valores vacíos](#handling-empty-values)) |
| **Recalcular cada noche** | Vuelve a ejecutar el cálculo una vez al día en cada ficha activa del tipo, para una fórmula que lee la fecha (consulte [Trabajar con fechas](#working-with-dates)) |

Un cálculo nuevo se guarda inactivo. Actívelo con el interruptor **Activo** de la lista.
Hasta entonces no calcula nada: su campo objetivo sigue siendo editable, guardar una ficha no lo ejecuta y **Recalcular** no está disponible en su fila.

### Qué puede tener como objetivo un cálculo { #what-a-calculation-can-target }

La lista **Campo Objetivo** ofrece los campos del tipo de ficha seleccionado cuyo tipo es uno de los siguientes:

| Tipo de campo | Lo que debe devolver la fórmula |
|------------|--------------------------------|
| **Número**, **Coste**, **Porcentaje** | Un número |
| **Texto** | Un texto |
| **Selección única** | La clave de una de las opciones del campo |
| **Booleano** | `True` o `False` |

Todo lo demás queda fuera de la lista y no puede calcularse:

* los campos de **texto multilínea**, **fecha**, **URL** y **selección múltiple**;
* las **etiquetas**. Un grupo de etiquetas no es un campo de un tipo de ficha, por lo que un cálculo no puede ni establecer las etiquetas de una ficha ni leerlas. Para derivar una etiqueta a partir de otros valores, añada un campo de selección única al tipo de ficha y apúntelo como objetivo.

## Sintaxis de Fórmulas

Las fórmulas utilizan un lenguaje de expresiones seguro y aislado. Puede hacer referencia a los campos de la ficha actual, a las fichas relacionadas e hijas, a la ficha principal y a las fechas del ciclo de vida.

!!! warning "Use la clave del campo, no su etiqueta"
    Los campos se referencian por su **clave**, normalmente en camelCase (`costTotalAnnual`),
    no por la etiqueta que se muestra en la ficha (`Costo anual total`). Un nombre que no
    existe se resuelve como `None`, y cualquier operación aritmética sobre `None` falla con un
    **error de evaluación** genérico.

    Puede consultar la clave en **Administrador > Metamodelo >** *(tipo de ficha)*, abriendo
    el campo y leyendo su **Clave**. Más sencillo: en el editor de fórmulas, las etiquetas
    situadas bajo el cuadro de fórmula listan `data.<clave>` para cada campo del tipo
    seleccionado, y al escribir `data.` se abre el autocompletado.

### Variables de Contexto

| Variable | Descripción | Ejemplo |
|----------|-------------|---------|
| `data.<claveDelCampo>` | Cualquier campo personalizado de la ficha actual, por su clave | `data.costTotalAnnual` |
| `data.name`, `data.description`, `data.status`, `data.subtype`, `data.approval_status`, `data.reference` | Propiedades integradas de la ficha | `data.subtype` |
| `data.lifecycle.<fase>` | Fechas del ciclo de vida, donde la fase es `plan`, `phaseIn`, `active`, `phaseOut` o `endOfLife` | `data.lifecycle.endOfLife` |
| `relations.<claveDelTipoDeRelación>` | Matriz de fichas vinculadas por ese tipo de relación, en cualquier dirección | `relations.relAppToITC` |
| `relation_count.<claveDelTipoDeRelación>` | Número de fichas vinculadas por ese tipo de relación | `relation_count.relAppToITC` |
| `children` | Matriz de fichas hijas directas (tipos jerárquicos) | `SUM(PLUCK(children, "attributes.costTotalAnnual"))` |
| `children_count` | Número de hijos directos | `children_count` |
| `parent` | La ficha principal (objeto con `id`, `name`, `type`, `subtype`, `attributes`, `lifecycle`), o `None` para una ficha raíz | `IF(parent, parent.attributes.businessCriticality, data.businessCriticality)` |
| `parent.lifecycle.<phase>` | Una fecha del ciclo de vida de la ficha principal, con las mismas fases que `data.lifecycle` | `IF(parent, parent.lifecycle.endOfLife, None)` |
| `hierarchy_level` | Profundidad de la ficha actual en su jerarquía padre-hijo (`1` = raíz, sin límite). `1` para tipos de ficha no jerárquicos | `hierarchy_level * 10` |

La clave del tipo de relación es la que aparece en **Administrador > Metamodelo >
Relaciones**, por ejemplo `relAppToITC` o `relInitiativeToApp`. La dirección no importa: una
ficha encuentra un tipo de relación bajo la misma clave tanto si está en el extremo origen
como en el destino. Las fichas archivadas se excluyen de `relations`, `relation_count` y
`children`.

### Leer campos de una ficha relacionada { #reading-fields-off-a-related-card }

Cada elemento de `relations.<claveDelTipoDeRelación>` y de `children` es un objeto
envoltorio, no los campos de la ficha relacionada directamente:

```json
{
  "id": "8f1c…",
  "name": "NexaCore ERP",
  "type": "Application",
  "attributes":     { "costTotalAnnual": 45000, "businessCriticality": "missionCritical" },
  "lifecycle":      { "active": "2021-03-01", "endOfLife": "2029-12-31" },
  "rel_attributes": { "costTotalAnnual": 12000 },
  "rel_lifecycle":  { "active": "2024-01-01" }
}
```

* `attributes` contiene los valores de los campos propios de la ficha relacionada.
* `lifecycle` contiene las fechas del ciclo de vida de la ficha relacionada, bajo las mismas
  claves de fase que `data.lifecycle` (`plan`, `phaseIn`, `active`, `phaseOut`, `endOfLife`).
  Una ficha sin fechas tiene un `lifecycle` vacío.
* `rel_attributes` contiene los valores almacenados **en el propio vínculo**, si el tipo de
  relación define un esquema de atributos. Por ejemplo, `relAppToITC` lleva su propio
  `costTotalAnnual`, de modo que puede registrar lo que una aplicación gasta en un componente
  de TI concreto.
* `rel_lifecycle` contiene las fechas almacenadas **en el propio vínculo**, si la relación las
  tiene. `relations` solo lista las relaciones vigentes hoy, así que son el inicio y el fin de
  una relación actual: una que ya terminó, o que aún no ha empezado, no está en la lista.

Un elemento de `children`, y `parent`, también llevan `lifecycle`, pero no `rel_attributes` ni
`rel_lifecycle`: un vínculo padre-hijo no es una relación.

Esto es importante para `PLUCK` y `FILTER`, que reciben una ruta de clave y por tanto
necesitan el prefijo `attributes.` para alcanzar un campo:

```
# Sumar el costo anual de los componentes de TI que usa esta aplicación
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))

# Sumar en su lugar el costo registrado en cada vínculo aplicación-componente
SUM(PLUCK(relations.relAppToITC, "rel_attributes.costTotalAnnual"))

# La primera fecha de fin de vida entre esos componentes de TI
EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))
```

Extraer una clave simple como `"costTotalAnnual"` la busca en el objeto envoltorio, no
encuentra nada y devuelve una lista de `None`, que `SUM` presenta como `0`. Una fórmula sobre
relaciones que insiste en devolver `0` es casi siempre un prefijo `attributes.` que falta.

### Gestión de valores vacíos { #handling-empty-values }

Un campo sin valor se resuelve como `None`, y `None` en una expresión aritmética provoca un
error. Envuelva con `COALESCE` todo campo que pueda estar vacío:

```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

`SUM`, `AVG`, `MIN` y `MAX` ya omiten las entradas no numéricas, así que no necesitan
protección.

### Trabajar con fechas { #working-with-dates }

Un campo de fecha, y cada fecha del ciclo de vida, llega a una fórmula como texto con la forma `YYYY-MM-DD`. Estas funciones trabajan con ellas:

* `TODAY()` devuelve la fecha de hoy con esa misma forma.
* `DAYS_BETWEEN(start, end)` devuelve los días completos desde `start` hasta `end`. Es negativo cuando `end` es la fecha anterior, y `None` cuando algún lado está vacío o no es una fecha, de modo que un campo de fecha vacío no hace fallar la fórmula.
* `YEAR(date)`, `MONTH(date)` y `DAY(date)` devuelven una parte de una fecha como número: el año, el mes (1 a 12) y el día del mes (1 a 31). Cada una devuelve `None` para un valor vacío o que no es una fecha.
* `EARLIEST(list)` y `LATEST(list)` devuelven la fecha más temprana y la más tardía de una lista, como la que `PLUCK` construye a partir de fichas relacionadas. Se omiten las entradas vacías, y el resultado es `None` cuando la lista no contiene ninguna fecha. `MIN` y `MAX` solo leen números, así que no pueden hacerlo.

**Días que faltan para un campo de fecha:**
```
DAYS_BETWEEN(TODAY(), data.endDate)
```

**Días desde que una ficha pasó a activa:**
```
DAYS_BETWEEN(data.lifecycle.active, TODAY())
```

**Un indicador en lugar de un número:**
```
IF(data.endDate is None, None, IF(data.endDate < TODAY(), "expired", "current"))
```

**¿Cae una fecha en el año en curso?**
```
YEAR(data.endDate) == YEAR(TODAY())
```

**El trimestre (1 a 4) en el que cae una fecha:**
```
IF(data.endDate is None, None, (MONTH(data.endDate) + 2) // 3)
```

**Días hasta que el primer componente de TI que usa una aplicación llega al fin de su vida:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife")))
```

**Días hasta que termina la primera de esas relaciones:**
```
DAYS_BETWEEN(TODAY(), EARLIEST(PLUCK(relations.relAppToITC, "rel_lifecycle.endOfLife")))
```

Las fechas del ciclo de vida funcionan igual en todos los sitios donde aparecen: `data.lifecycle.<phase>` en la propia ficha, `parent.lifecycle.<phase>` en su ficha principal y `"lifecycle.<phase>"` como ruta de clave sobre fichas relacionadas o `children` (consulte [Leer campos de una ficha relacionada](#reading-fields-off-a-related-card)). El editor de fórmulas lista las cinco fechas de `data.lifecycle` en **Campos disponibles** y las sugiere tras `data.lifecycle.`.

Las fechas con esta forma se comparan correctamente con `<`, `<=`, `>`, `>=` y `==`, como en el último ejemplo. Use `DAYS_BETWEEN` para una diferencia: restar una fecha de otra es un error.

!!! warning "Una fórmula que usa TODAY() necesita «Recalcular cada noche»"
    Un valor calculado se almacena y, por defecto, solo se recalcula cuando se guarda la ficha (consulte [Cuándo se ejecutan los cálculos](#when-calculations-run)). Por eso una cuenta atrás se quedaría en el número del día en que se guardó cada ficha por última vez. Active **Recalcular cada noche** en el cálculo para mantenerla al día. La lista muestra una advertencia en un cálculo que usa `TODAY()` sin ese interruptor.

«Hoy» es el día del servidor en UTC, el mismo para todos los usuarios: cerca de la medianoche puede diferir de la fecha de su propio reloj.

### Datos de PML en fichas de Iniciativa { #ppm-data-on-initiative-cards }

Para fórmulas de filas de presupuesto, coste o factura, utilice los [campos financieros PML](settings.md#pml-budget-costs). Esta página explica cálculos de campos de tarjeta.

La raíz `ppm` expone a las fórmulas los datos del módulo PML: las líneas de presupuesto y de costo, separadas entre capex y opex y desglosadas por ejercicio fiscal —un detalle que los atributos consolidados `data.costBudget` / `data.costActual` de la ficha no pueden dar—, y las cifras de ejecución de la iniciativa: su avance global, sus paquetes de trabajo, tareas y riesgos, y el último informe de estado.

| Variable | Descripción |
|----------|-------------|
| `ppm.capexBudget`, `ppm.opexBudget`, `ppm.totalBudget` | Presupuesto previsto, de las líneas de presupuesto de PML |
| `ppm.capexPlanned`, `ppm.opexPlanned`, `ppm.totalPlanned` | Importes previstos en las líneas de costo de PML |
| `ppm.capexActual`, `ppm.opexActual`, `ppm.totalActual` | Reales en las líneas de costo de PML |
| `ppm.byYear` | Las mismas nueve medidas por ejercicio fiscal, como lista `{year, capexBudget, …}` |
| `ppm.currentFiscalYear` | El ejercicio fiscal en el que cae la fecha de hoy |
| `ppm.unscheduledPlanned`, `ppm.unscheduledActual` | Líneas de costo sin fecha: cuentan en los totales, pero no pertenecen a ningún ejercicio |
| `ppm.unscheduledCapexActual` | El gasto real CapEx de esas líneas de costo sin fecha |
| `ppm.unscheduledOpexActual` | El gasto real OpEx de esas líneas de costo sin fecha |
| `ppm.completion` | Avance global en % — la media de los paquetes de trabajo de nivel superior, exactamente el número que muestra la pestaña de visión general de la iniciativa |
| `ppm.wbsCount`, `ppm.milestoneCount` | Número de paquetes de trabajo y de hitos |
| `ppm.taskCount`, `ppm.tasksTodo`, `ppm.tasksInProgress`, `ppm.tasksDone`, `ppm.tasksBlocked` | Recuento de tareas, en total y por estado |
| `ppm.tasksOverdue` | Tareas con la fecha de vencimiento pasada que no están hechas |
| `ppm.riskCount`, `ppm.risksOpen`, `ppm.riskScoreMax` | Riesgos de PML: todos, aún abiertos y la puntuación de riesgo más alta |
| `ppm.reportCount`, `ppm.reportDate` | Cuántos informes de estado existen y la fecha del más reciente (`None` hasta que haya uno) |
| `ppm.scheduleHealth`, `ppm.costHealth`, `ppm.scopeHealth` | Los indicadores de salud del último informe de estado: `onTrack`, `atRisk` u `offTrack` (`None` hasta que haya uno) |

`byYear` es una lista y no un objeto indexado por año, de modo que las funciones habituales `FILTER` y `PLUCK` funcionan sobre ella:

```
# Presupuesto capex total de todos los ejercicios
ppm.capexBudget

# Solo el presupuesto capex del ejercicio actual
SUM(PLUCK(FILTER(ppm.byYear, "year", ppm.currentFiscalYear), "capexBudget"))

# Presupuesto capex de cada Iniciativa vinculada a esta ficha
SUM(PLUCK(relations.relInitiativeToApp, "ppm.capexBudget"))

# Avance global y un indicador de ejecución del último informe de estado
ppm.completion
IF(ppm.tasksOverdue > 0, "En riesgo", COALESCE(ppm.scheduleHealth, "Sin informe"))
```

* **Un ejercicio fiscal lleva el nombre del año natural en el que termina.** Con inicio en octubre, el 15 oct 2025 cae en el EF2026 y el 30 sep 2025 en el EF2025. Con el inicio en enero por defecto, el ejercicio es simplemente el año natural.
* **Las líneas de presupuesto y de costo obtienen su ejercicio de fuentes distintas.** Una línea de presupuesto lleva el ejercicio que usted escribió; el de una línea de costo se deduce de su fecha. Si su organización nombra los ejercicios por el año de *inicio*, ambos discreparán.
* `total*` es la suma de todas las líneas, no `capex + opex`. Una línea cuya categoría no sea ninguna de las dos (de una importación, por ejemplo) sigue contando en el total.
* Una ficha que no es una Iniciativa lee todas las medidas `ppm` como `0` con `byYear` vacío, así que una fórmula en el tipo equivocado devuelve cero en lugar de fallar. Los campos del último informe se leen como `None` y no como `0` —«todavía no hay informe» y «en curso» son hechos distintos—, así que protéjalos con `COALESCE`.

Editar una línea de presupuesto o de costo de PML, un paquete de trabajo, una tarea, un riesgo o un informe de estado vuelve a ejecutar los cálculos de la iniciativa, así que todo lo derivado se actualiza de inmediato y el cambio aparece en la pestaña Historial de la ficha. Las fichas que leen los datos de PML de *otra* ficha a través de una relación no se refrescan; vea [Cuándo se ejecutan los cálculos](#when-calculations-run).

#### Mostrar el avance de una iniciativa en una ficha o en un portal { #show-initiative-progress-on-a-card-or-a-portal }

El avance de una iniciativa vive en su pestaña de visión general; las fichas y los portales publicados solo muestran atributos. Para poner el mismo número en la ficha y en un [portal web](web-portals.md):

1. En **Admin → Metamodelo**, añada un campo de tipo **Porcentaje** al tipo Iniciativa —por ejemplo `progress`, con la etiqueta *Avance*—. Se muestra como una barra de progreso.
2. En **Admin → Cálculos**, añada un cálculo sobre Iniciativa con la fórmula `ppm.completion`, apunte a ese campo y actívelo.
3. En las propiedades del portal, marque el campo para la lista de fichas y la vista de detalle.

A partir de entonces, marcar una tarea como hecha, editar el porcentaje de finalización de un paquete de trabajo o eliminar uno mueve la barra dondequiera que se muestre la ficha.

#### Acumular cifras de PML a lo largo de la jerarquía de iniciativas { #rolling-ppm-figures-up-the-initiative-hierarchy }

La cartera de PML muestra en un padre sin líneas de presupuesto ni de coste propias el total de las iniciativas que tiene por debajo, pero esa cifra solo existe en el tablero. Para mostrar en un programa —en el inventario, los informes y los portales— el presupuesto de todo lo que tiene debajo, use un único cálculo que lea el resultado de sus hijas:

1. En **Admin → Metamodelo**, añada un campo de tipo **Costo** al tipo Iniciativa —por ejemplo `rolledUpBudget`, con la etiqueta *Presupuesto acumulado*—.
2. En **Admin → Cálculos**, añada un cálculo sobre Iniciativa con la fórmula `ppm.totalBudget + SUM(PLUCK(children, "attributes.rolledUpBudget"))`, apunte a ese campo y actívelo.
3. Ejecútelo una vez desde la lista para rellenar las iniciativas que ya existen.

La misma fórmula sirve para todos los niveles: un proyecto suma su propio presupuesto a nada, un programa suma el suyo a los totales de sus proyectos, y así sucesivamente hacia arriba. Como cada nivel lee lo que contienen sus hijas, el orden importa, y Turbo EA se encarga de ello: una ejecución manual procesa la jerarquía empezando por el nivel más profundo, y un cambio en una línea de presupuesto, una línea de costo, un paquete de trabajo, una tarea, un riesgo o un informe de estado vuelve a ejecutar los ancestros de la iniciativa, empezando por el padre directo. Sustituya `ppm.totalBudget` por `ppm.totalActual`, `ppm.capexBudget` o cualquier otra medida `ppm` para acumular otra cifra: un campo por cifra.

### Funciones Incorporadas { #built-in-functions }

| Función | Descripción | Ejemplo |
|---------|-------------|---------|
| `IF(condición, valor_verdadero, valor_falso)` | Lógica condicional. Solo se evalúa la rama elegida | `IF(data.businessCriticality == "missionCritical", 100, 25)` |
| `SUM(matriz)` | Suma de valores numéricos | `SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `AVG(matriz)` | Promedio de valores numéricos | `AVG(PLUCK(children, "attributes.numberOfUsers"))` |
| `MIN(matriz)` | Valor mínimo | `MIN(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `MAX(matriz)` | Valor máximo | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| `COUNT(matriz)` | Número de elementos | `COUNT(relations.relAppToInterface)` |
| `ROUND(valor, decimales)` | Redondear un número | `ROUND(data.costTotalAnnual / 12, 2)` |
| `ABS(valor)` | Valor absoluto | `ABS(data.budgetVariance)` |
| `LN(valor)` | Logaritmo natural. Devuelve `None` para cero, valores negativos y entradas no numéricas | `LN(data.numberOfUsers)` |
| `COALESCE(a, b, ...)` | Primer valor no nulo | `COALESCE(data.customScore, 0)` |
| `LOWER(texto)` | Texto en minúsculas | `LOWER(data.productName)` |
| `UPPER(texto)` | Texto en mayúsculas | `UPPER(data.subtype)` |
| `CONCAT(a, b, ...)` | Unir cadenas de texto | `CONCAT(data.name, " (", data.subtype, ")")` |
| `CONTAINS(texto, búsqueda)` | Verificar si el texto contiene una subcadena | `CONTAINS(data.description, "legacy")` |
| `PLUCK(matriz, ruta)` | Extraer una ruta de clave de cada elemento | `PLUCK(relations.relAppToITC, "attributes.costTotalAnnual")` |
| `FILTER(matriz, ruta, valor)` | Conservar los elementos cuya ruta de clave sea igual a un valor | `FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise")` |
| `MAP_SCORE(valor, mapeo)` | Mapear valores categóricos a puntuaciones | `MAP_SCORE(data.businessCriticality, {"missionCritical": 3, "businessCritical": 2})` |
| `TODAY()` | Fecha de hoy (UTC) como `YYYY-MM-DD`, la forma en que se almacena un campo de fecha | `data.endDate < TODAY()` |
| `DAYS_BETWEEN(start, end)` | Días completos desde `start` hasta `end`. Devuelve `None` si alguno está vacío o no es una fecha | `DAYS_BETWEEN(TODAY(), data.endDate)` |
| `YEAR(valor)` | El año de una cadena de fecha ISO (por ejemplo "2024-09-10", o una cadena de fecha y hora) como número. No devuelve nada (`None`) para un valor vacío o no válido, ni para un valor que no sea texto | `YEAR(data.startDate)` |
| `MONTH(date)` | Mes de una fecha, de 1 a 12. Devuelve `None` si está vacía o no es una fecha | `(MONTH(data.endDate) + 2) // 3` |
| `DAY(date)` | Día del mes de una fecha, de 1 a 31. Devuelve `None` si está vacía o no es una fecha | `DAY(data.lifecycle.active)` |
| `EARLIEST(array)` | Fecha más temprana de una lista, como `YYYY-MM-DD`. Se omiten las entradas vacías; `None` si no hay ninguna fecha | `EARLIEST(PLUCK(relations.relAppToITC, "lifecycle.endOfLife"))` |
| `LATEST(array)` | Fecha más tardía de una lista, como `YYYY-MM-DD`. Se omiten las entradas vacías; `None` si no hay ninguna fecha | `LATEST(PLUCK(children, "lifecycle.active"))` |

También están disponibles las funciones integradas seguras de Python `len`, `str`, `int`,
`float`, `bool`, `abs`, `round`, `min`, `max` y `sum`, junto con los operadores y
comparaciones habituales.

### Lo que puede contener una fórmula { #what-a-formula-may-contain }

Una fórmula se rechaza cuando no puede leerse o cuando usa una de cinco formas no permitidas:

| No permitido | Ejemplo | Escribir en su lugar |
|---|---|---|
| `relations` o `relation_count` sin un tipo de relación | `len(relations)`, `relations.get("relAppToITC")` | `relations.relAppToITC`, `relation_count.relAppToITC` |
| Una llamada a método sobre un valor | `data.name.lower()` | `LOWER(data.name)` |
| Una comprensión o una expresión generadora | `[e.name for e in relations.relAppToITC]` | `PLUCK(relations.relAppToITC, "name")` |
| Un argumento `key` que no es texto entre comillas | `max(relations.relAppToITC, key=len)` | `MAX(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))` |
| Una línea que no es una sola expresión ni una asignación `nombre = expresión` | `import os`, `x += 1`, `if data.x: 1`, `a; b` | Una expresión por línea: `x = data.a`, después `x + 1` |

Solo se pueden llamar las [funciones integradas](#built-in-functions), y únicamente por su nombre. Indicar el tipo de relación es lo que permite a Turbo EA cargar solo las relaciones que lee una fórmula.

Un tipo de relación cuya clave es también el nombre de un método de diccionario (`items`, `keys`, `values`, `copy`, `get`...) se lee con corchetes: `relations["items"]`.

Una fórmula con un error de sintaxis o con una de estas formas se trata igual en todas partes:

* **Al guardar y al activar**, un cálculo se rechaza y el mensaje indica qué cambiar. No se guarda nada. Sigue pudiendo renombrar un cálculo o cambiar su destino sin tocar la fórmula.
* **Un cálculo que ya estaba activo** con una fórmula así se desactiva en el próximo inicio de Turbo EA. El motivo aparece en el cálculo y se registra en el Registro de seguridad. Corrija la fórmula y vuelva a activar el cálculo.
* **Una importación de espacio de trabajo o un content pack de una extensión** que traiga un cálculo así como activo lo instala desactivado y lo incluye en los errores de la sección Cálculos, en la vista previa y tras la importación.

### Ejemplos de Fórmulas { #example-formulas }

**Suma de varios campos de costo de la misma ficha:**
```
COALESCE(data.licenseCost, 0) + COALESCE(data.supportCost, 0) + COALESCE(data.infraCost, 0)
```

**Costo anual total de los componentes de TI que usa una aplicación:**
```
SUM(PLUCK(relations.relAppToITC, "attributes.costTotalAnnual"))
```

**Puntuación de riesgo basada en la criticidad:**
```
IF(data.businessCriticality == "missionCritical", 100, IF(data.businessCriticality == "businessCritical", 75, 25))
```

**Cantidad de interfaces relacionadas:**
```
relation_count.relAppToInterface
```

**Cantidad de aplicaciones on-premise en una organización:**
```
COUNT(FILTER(relations.relOrgToApp, "attributes.hostingType", "onPremise"))
```

**Consolidar un costo desde las fichas hijas:**
```
SUM(PLUCK(children, "attributes.costTotalAnnual"))
```

**Ubicación en el Modelo TIME (Tolerate / Invest / Migrate / Eliminate)**, el mismo ejemplo que verá en el panel **Referencia de fórmulas** dentro de **Admin → Metamodelo → Cálculos** al crear un nuevo cálculo. Tipo objetivo = `Application`, campo objetivo = `timeModel`. Lee los campos integrados **Idoneidad funcional** e **Idoneidad técnica**, por lo que funciona en una instalación estándar sin agregar ningún campo:
```
# ── TIME Model (Tolerate / Invest / Migrate / Eliminate) ──
# Target: Application → TIME Model. Uses the built-in fields
# functionalSuitability and technicalSuitability.
#
# Each rating maps to a 1-4 score (4 = best); threshold 2.5:
#   Invest    = high functional + high technical
#   Migrate   = high functional + low technical
#   Tolerate  = low functional  + high technical
#   Eliminate = low functional  + low technical
#
ff = MAP_SCORE(data.functionalSuitability, {"perfect": 4, "appropriate": 3, "insufficient": 2, "unreasonable": 1})
tf = MAP_SCORE(data.technicalSuitability, {"fullyAppropriate": 4, "adequate": 3, "unreasonable": 2, "inappropriate": 1})
IF(ff is None or tf is None, None, IF(ff >= 2.5, IF(tf >= 2.5, "invest", "migrate"), IF(tf >= 2.5, "tolerate", "eliminate")))
```

Como muestra el ejemplo, una fórmula puede ocupar varias líneas. Una línea con la forma
`nombre = expresión` almacena un valor intermedio que las líneas posteriores pueden reutilizar,
y el valor de la última línea es el que se escribe en el campo objetivo.

Este es también el ejemplo de trabajo referenciado por la [Guía para principiantes de EA](../beginners-guide/customise-the-metamodel.md#option-derive-a-field-automatically-with-a-calculation).

**Los comentarios** se admiten usando `#`:
```
# Calcular puntuación de riesgo ponderada
IF(data.businessCriticality == "missionCritical", data.riskScore * 2, data.riskScore)
```

## Rellenar solo si está vacío { #fill-only-when-empty }

Active **Rellenar solo si está vacío**, debajo de *Tratar los números vacíos como cero*, para convertir un cálculo en una **regla de relleno**. Una regla de relleno escribe su resultado solo mientras el campo objetivo no tenga valor: el campo no existe, es texto vacío o es una lista vacía. Una vez que el campo tiene un valor, la regla nunca lo vuelve a cambiar, aunque la fórmula diera ahora otro resultado. Úsela para valores que deben fijarse una vez y dejarse después a las personas, como una prioridad por defecto, o un estado derivado de una fecha.

![Rellenar solo si está vacío en el editor de cálculos](../assets/img/es/113_admin_calculo_rellenar_si_vacio.png)

La lista muestra una pequeña insignia **Rellena vacíos** en cada regla de relleno.

* **El campo sigue siendo editable.** Un campo al que apuntan solo reglas de relleno no queda bloqueado y no lleva la insignia «calculado» en la página de la ficha, de modo que las personas pueden establecerlo o cambiarlo a mano. Si un cálculo ordinario también apunta al mismo campo, el campo sigue bloqueado, porque ese cálculo lo gestiona.
* **Cuándo se ejecuta.** Una regla de relleno se ejecuta:
    * cuando se **crea** una ficha de su tipo, una a una o en masa (por ejemplo, las filas que añade una importación de Excel), y cuando una ficha se **guarda**, incluidos los guardados hechos mediante encuestas, extensiones e importaciones de catálogo;
    * cuando usted pulsa **Ejecutar** en el cálculo. El informe de ejecución indica cuántas fichas se rellenaron;
    * cada noche a las **00:15 UTC**, para cada regla de relleno activa, en las fichas cuyo campo objetivo siga vacío.
* **Cuándo no se ejecuta.** Los cambios de relaciones, PPM, TurboLens y las escrituras de edición masiva no ejecutan las reglas de relleno, y tampoco una importación de espacio de trabajo, para que un espacio importado siga siendo fiel a su origen. La pasada nocturna pone al día esas fichas.
* **Los resultados vacíos o no válidos se omiten.** Si la fórmula da un resultado vacío, no se escribe nada. En un campo de selección única o múltiple, un resultado que no es una opción de ese campo tampoco se escribe. Ninguno de los dos casos es un error, así que el cálculo no se pone en rojo.
* **Las aprobaciones y las notificaciones no se ven afectadas.** Un relleno nunca pasa una ficha aprobada a *Roto* ni notifica a las partes interesadas.
* **Historial.** Cada relleno aparece en el historial de la ficha. Los rellenos de una misma pasada nocturna forman un único lote de mutación, que puede revertirse.
* **Probar.** En una regla de relleno guardada, **Probar** indica si escribiría: el valor que escribiría, o el motivo por el que no lo haría: el campo ya tiene valor, el resultado no es una opción válida, el resultado está vacío o la fórmula tiene un error. Probar no escribe nada.

Por ejemplo, en un tipo Iniciativa cuyos campos Fecha de inicio e Inicio real son campos de fecha, estas dos reglas de relleno asignan un estado y un ejercicio una sola vez, a las fichas que no tienen ninguno de los dos:

```
# Target: status
IF(data.actualStart is None, "notYetStarted", IF(data.actualStart > TODAY(), "notYetStarted", "onTrack"))

# Target: fiscalYear
IF(YEAR(data.startDate) is None, None, CONCAT("fy", YEAR(data.startDate) % 100))
```

Una fecha de inicio cuyo año no tiene una opción correspondiente, por ejemplo 2005 que da `fy5`, no se escribe, y el campo queda vacío.

## Validar y probar

El editor de fórmulas ofrece dos comprobaciones distintas, y se comportan de forma diferente:

* **Validar** ejecuta la fórmula contra una ficha sintética. Cada campo numérico recibe el
  valor ficticio `1`, y la ficha **no tiene relaciones, ni hijos, ni datos propios de ficha
  principal**. Confirma que la sintaxis se analiza correctamente y que los nombres utilizados
  existen, pero una fórmula que agrega sobre `relations` o `children` siempre mostrará `0` o
  un resultado vacío aquí. Es lo esperado y no indica que la fórmula esté rota.
* **Probar**, disponible en un cálculo guardado, se ejecuta contra una ficha real que usted
  elige. Es la opción adecuada para todo lo que involucre relaciones, hijos o la ficha
  principal. No se escribe nada en la ficha, el resultado solo se le muestra a usted.

Se ejecutan tres comprobaciones más sin que usted las pida:

* **Una fórmula que no puede ejecutarse se rechaza al guardar y al activar.** Un paréntesis que falta o una expresión incompleta se detectan antes de que lleguen a una ficha, al igual que las cinco formas de [Lo que puede contener una fórmula](#what-a-formula-may-contain). En caso de error de sintaxis, el mensaje indica qué instrucción de la fórmula es incorrecta, contando desde 1 y omitiendo las líneas en blanco y los comentarios. Una fórmula escrita correctamente se guarda aunque Validar no pueda previsualizarla.
* **Una clave de campo que no existe se rechaza al guardar.** El error indica la clave y sugiere la más parecida que sí existe, de modo que `data.LicenseCost` se detecta antes de llegar a una ficha, en lugar de fallar en todas. Solo se comprueban la fórmula y el tipo de destino, y únicamente cuando los cambia, para que un cálculo antiguo pueda seguir renombrándose o reordenándose.
* **Una clave de `PLUCK` o `FILTER` que no puede coincidir produce una advertencia.** Leer un campo de una ficha relacionada sin el prefijo `attributes.` no genera ningún error: devuelve `0` en silencio para siempre, así que una advertencia es la única forma de descubrirlo. Las advertencias nunca bloquean el guardado; aparecen bajo la fórmula y como una etiqueta en la lista de cálculos.

## Leer los resultados de una ejecución manual

Una ejecución manual evalúa los cálculos activos en las fichas disponibles para usted. Un cálculo inactivo no tiene la acción **Recalcular**. Si no hay fichas activas en el ámbito, el resultado indica que no había fichas disponibles. Si no se ejecutó ninguna fórmula, compruebe si hay reglas activas y si sus campos de destino aún necesitan completarse. Una regla que solo rellena campos vacíos puede omitir todas las fichas si ya tienen valores.

Solo las fichas modificadas por una fórmula necesitan una nueva puntuación de calidad de datos. Seleccione **Ver detalles** en el resultado para ver el desglose.

* **Un bloque por cálculo**, con el número de fichas calculadas sin errores y el número de
  fallidas. Todos los cálculos activos del tipo se ejecutan juntos, así que esto es lo que
  indica cuál es el culpable.
* **Una fila por cada error distinto**, con el número de fichas afectadas. Una fórmula
  incorrecta lo es de la misma manera en todas partes: veintiún fallos suelen ser una sola
  corrección, no veintiuna.
* **Las fichas en sí**, listadas bajo cada error y enlazadas, para abrir una y ver los datos que
  la rompieron. Se listan como máximo diez por error; si hubo más, el resto se muestra como un
  recuento.

**Copiar informe** coloca todo el desglose en el portapapeles como texto plano.

El indicador de estado en la lista de cálculos refleja la misma ejecución: rojo si alguna ficha
falló, verde solo cuando todas se calcularon.

## Cuándo se ejecutan los cálculos { #when-calculations-run }

Los cálculos de una ficha se reevalúan cuando:

* la ficha se crea;
* la ficha se guarda cuando uno de sus cálculos lee los campos propios de la ficha (`data`), es una [regla de relleno](#fill-only-when-empty) o no lee nada de la ficha (solo `TODAY()`);
* se crea, modifica o elimina una relación que toca la ficha, cuando uno de los cálculos de la ficha lee ese tipo de relación (`relations.<type>`, `relation_count.<type>`). Cada extremo de la relación se comprueba por separado;
* la ficha se reasigna a otro padre, cuando uno de sus cálculos lee `parent`, `hierarchy_level`, `children` o los campos propios de la ficha. Se hace la misma comprobación para cada ficha inferior cuyo nivel haya cambiado;
* se escribe un valor a mano en un campo calculado (desde la API, una importación o una extensión): el cálculo se ejecuta de inmediato y devuelve su resultado al campo;
* usted ejecuta el cálculo manualmente desde la lista, lo que lo evalúa para todas las fichas
  del tipo objetivo y guarda los resultados;
* cada noche a las **00:15 UTC**, en cada ficha que aún tenga un objetivo vacío de una [regla de relleno](#fill-only-when-empty) activa; consulte [Cuándo se ejecutan los cálculos](#nightly-pass) para saber qué hace esa pasada;
* cambia una línea de presupuesto, una línea de costo, un paquete de trabajo, una tarea, un
  riesgo o un informe de estado de PML en la ficha, para una Iniciativa.
* el cambio anterior se produce en una Iniciativa situada más abajo en la jerarquía: todas
  las Iniciativas por encima de ella se recalculan también, empezando por el padre directo, de
  modo que una [acumulación](#rolling-ppm-figures-up-the-initiative-hierarchy) sigue al cambio;
* pasa la noche, para un cálculo con **Recalcular cada noche** activado (consulte
  [Recalcular cada noche](#recalculating-every-night)).

Cuando un cambio sí ejecuta los cálculos de una ficha, se ejecutan todos, no solo los que leen lo que cambió. Cuando no los ejecuta, el guardado o el cambio de la relación es igual en todo lo demás: la puntuación de calidad de datos y los totales de costos se siguen actualizando.

!!! warning "Después de activar o editar un cálculo, pulse «Recalcular»"
    Activar o editar un cálculo no ejecuta nada por sí mismo. Un cálculo que solo lee relaciones, el padre o las hijas ya no se calcula en el siguiente guardado de una ficha, así que su campo queda vacío o desactualizado hasta que pulse **Recalcular** para el tipo.

Una ejecución manual evalúa las fichas de un tipo jerárquico empezando por el nivel más
profundo, las hijas antes que su padre, de modo que una fórmula que lee los valores calculados
de sus hijas queda resuelta en una sola ejecución. Una ejecución nocturna hace lo mismo.

**No** se reevalúan cuando se edita otra ficha de la que la fórmula lee datos. Si cambia un costo en un componente de TI, la aplicación que lo agrega no se moverá hasta que un cambio en esa aplicación ejecute sus cálculos (consulte la lista de arriba) o ejecute el cálculo para el tipo. Para agregaciones sobre datos que mantienen otras personas, ejecute el cálculo periódicamente o después de una importación masiva, o active **Recalcular cada noche** para él.

Una fórmula que usa `TODAY()` se actualiza cuando se guarda la ficha o se ejecuta el cálculo. La pasada nocturna es la única excepción, y solo llega a algunas fichas. Para cada ficha que aún tenga al menos un objetivo de relleno vacío, la pasada nocturna ejecuta todos los cálculos de esa ficha, incluidos los ordinarios, y recalcula sus costos derivados y su puntuación de calidad de datos. El historial de la ficha solo muestra una entrada cuando una regla de relleno escribe realmente un valor. Así, una fórmula ordinaria que usa `TODAY()` también se actualiza de noche, pero solo en esas fichas. En las demás fichas se mantiene como estaba hasta que ocurre uno de esos eventos.
{: #nightly-pass }

!!! note "Nota"
    Lo mismo se aplica a los valores derivados de `parent` y `hierarchy_level`: se actualizan
    al reasignar el padre y en una ejecución manual, no en cada edición de la ficha principal.
    Proteja siempre una referencia a `parent` con `IF(parent, …)` para que las fichas raíz,
    donde `parent` es `None`, no den error.

### Recalcular cada noche { #recalculating-every-night }

**Recalcular cada noche** es un interruptor de cada cálculo, desactivado por defecto. Cuando está activado, el cálculo se vuelve a ejecutar una vez al día, poco después de la medianoche UTC, en cada ficha activa de su tipo objetivo. Existe para fórmulas que leen la fecha, como una [cuenta atrás hasta una fecha de fin](#working-with-dates), cuyo resultado cambia aunque nadie guarde nada.

* **Solo se vuelven a ejecutar los cálculos con el interruptor activado.** Cualquier otro cálculo del mismo tipo conserva el valor de su última ejecución. Por eso un cálculo que lee el resultado de un cálculo nocturno también necesita el interruptor, con un [orden de ejecución](#execution-order) mayor.
* **La ejecución no es una edición.** La fecha de *Modificación* de una ficha no cambia y no se añade nada a su historial. Su puntuación de calidad de datos se actualiza, ya que un campo calculado cuenta para ella.
* **Activarlo no lo ejecuta.** Los valores aparecen con la siguiente ejecución nocturna. Para tenerlos de inmediato, use **Recalcular** en la lista.
* **Última ejecución** en la lista muestra cuándo se ejecutó el cálculo por última vez, incluidas las ejecuciones nocturnas.

La ejecución abarca cada noche todas las fichas del tipo, así que reserve el interruptor para los cálculos que lo necesiten.

## Orden de Ejecución { #execution-order }

Cuando múltiples cálculos tienen como objetivo el mismo tipo de ficha, se ejecutan en el orden especificado por su valor de **orden de ejecución**. Esto es importante cuando un cálculo depende del resultado de otro: establezca la dependencia para que se ejecute primero (número menor).

Turbo EA rechaza un conjunto de cálculos que formaría un ciclo, por ejemplo un campo A calculado a partir del campo B mientras B se calcula a partir de A.
