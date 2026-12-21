# Lista maestra de proyectos (PML)

Abra **Gestión de proyectos → Lista de proyectos** en la navegación principal para seguir las fichas de Iniciativa, los presupuestos, los riesgos, las tareas y los plazos. Esto abre el espacio de trabajo Project Master List existente, que reúne informes de estado, seguimiento financiero y vistas de Gantt.

La página de inicio tiene dos pestañas: **Coste de construcción**, la primera y la que se abre por defecto, y **Portafolio**, el tablero de iniciativas. Un enlace a `/ppm` sin pestaña, o con una pestaña que no reconoce, abre Coste de construcción; el tablero Portafolio está en `/ppm?tab=portfolio`.

!!! note
    El módulo PML puede ser habilitado o deshabilitado por un administrador en [Configuración](../admin/settings.md). Cuando está deshabilitado, la navegación y funciones de PML quedan ocultas.

## Coste de construcción {: #build-cost }

![Informe PML de coste de ejecución](../assets/img/es/107_ppm_coste_ejecucion.png)

**Coste de construcción** muestra lo que cuesta la cartera de iniciativas, desglosado por Proveedor, con el importe ERP imputado. Es el mismo informe que la entrada **Coste de construcción** del menú **Informes**, que lo abre en `/reports/build-cost` (la entrada se oculta cuando PML está desactivado). El informe **Costes de operación** del mismo menú cubre solo aplicaciones y componentes de TI; los dos no coinciden a propósito, porque Coste de construcción informa por iniciativa.

El informe enumera **solo las iniciativas cuyos costes puede ver**, y solo las activas: una iniciativa archivada no se cuenta. Cada iniciativa cuenta solo **sus propias** líneas. Una iniciativa padre no suma las iniciativas que tiene debajo, y la página lo indica bajo las tarjetas de totales. Cada total es la suma de las iniciativas que el informe enumera. Si no ve los costes de ninguna iniciativa, el informe muestra *No hay iniciativas que informar.* y no dice nada sobre el acceso.

### Barra de herramientas

- **Todas las fichas** — limita el informe a las iniciativas que elija. Sus iniciativas hijas también se incluyen.
- **Time Travel** — el ejercicio fiscal, con el actual seleccionado al principio. Ofrece los años que tienen líneas (véase [Años fiscales](#build-cost-fiscal-years)).
- **Filtros** — los campos de la Iniciativa y las fichas relacionadas, como en el panel del Portafolio, con **Incluir subfichas**. No se ofrecen etiquetas. Los filtros los aplica el servidor, así que una cifra y la lista que suma siempre coinciden.

Use la barra de título para imprimir el informe o guardarlo como informe guardado.

### Años fiscales {: #build-cost-fiscal-years }

Cada línea pertenece al año en que tiene fecha: una línea de presupuesto a su ejercicio, una línea de coste y su importe ERP a su fecha. Una iniciativa cuenta en el año elegido cuando tiene alguna línea en ese año. Presupuesto y coste nunca se mezclan entre ejercicios en una misma cifra. Los ejercicios empiezan en el mes que se define en [Configuración](../admin/settings.md#fiscal-year-start).

- **Partidas de coste sin fecha** no pertenecen a ningún año. Su total aparece en una nota: *Partidas de coste sin fecha: …, fuera de todos los ejercicios*.
- **El año previsto** (el ejercicio actual + 1) también se ofrece. Coste y ERP muestran cero allí, y una nota lo indica.

### Filtro por Proveedor

El filtro **Proveedor** restringe las líneas, no solo las iniciativas. Con un Proveedor elegido, el informe conserva las iniciativas vinculadas a él y cuenta solo las líneas de ese Proveedor, de modo que el total se lee como *cuánto va a este Proveedor*. Cada partida de coste tiene un **Proveedor efectivo**: el suyo propio o, si no tiene, el del presupuesto al que pertenece, que es el Proveedor padre.

- Una línea de presupuesto cuenta cuando su Proveedor es uno de los Proveedores elegidos.
- Una línea de coste y su importe ERP cuentan cuando el Proveedor de su línea de presupuesto, o su Proveedor efectivo, es uno de los Proveedores elegidos.

Así, con un Proveedor **padre** elegido, cuentan sus líneas de presupuesto, y también las líneas de coste de ese Proveedor y de sus hijos. Con un Proveedor **hijo** elegido, cuentan las líneas de coste de ese Proveedor, pero ninguna línea de presupuesto, porque el presupuesto lo tiene el Proveedor padre. En ese caso, una nota de la página lo indica: el Proveedor hijo aparece sin presupuesto, y Presupuesto utilizado e Iniciativas por encima del presupuesto aparecen entonces sin presupuesto. Un Proveedor que no puede leer se muestra como *Sin especificar* y no coincide con nada. Cada otro filtro selecciona iniciativas y conserva todas sus líneas.

### Tarjetas de indicadores

| Tarjeta | Significado |
|------|---------|
| **Iniciativas** | El número de iniciativas del informe |
| **Presupuesto asignado** | Líneas de presupuesto del año |
| **Coste total asignado** | Coste real de las líneas de coste |
| **ERP total** | Importes ERP de las líneas de coste con fecha en el año |
| **Presupuesto utilizado** | Coste ÷ presupuesto, en porcentaje. Con un presupuesto de 0 muestra *n/d* |
| **Presupuesto restante** | Presupuesto − coste |
| **Iniciativas por encima del presupuesto** | Iniciativas cuyo coste es mayor que su presupuesto. Con un presupuesto de 0, una iniciativa con cualquier coste cuenta como por encima del presupuesto |

Una segunda fila ofrece una **estimación del valor ganado** para toda la cartera: **CPI**, **EAC** y **Variación al finalizar**, con las mismas fórmulas que la pestaña **Presupuesto y costes** de una iniciativa. Cada tarjeta tiene una **(i)** con la fórmula, un ejemplo resuelto y el número de iniciativas excluidas. El CPI de la cartera es la suma del valor ganado dividida entre la suma de los costes, sobre las iniciativas que tienen un Porcentaje de finalización (incluido 0 %), un coste y un presupuesto; el EAC y la variación al finalizar usan el presupuesto de esas mismas iniciativas. La fila cubre las iniciativas del informe que tienen al menos una línea contada en cualquier año, y usa totales acumulados, así que no sigue el ejercicio fiscal. Cada iniciativa cuenta solo sus propias líneas, por lo que el CPI de un programa aquí puede diferir del de su página. Si no hay nada que calcular, o si el CPI es 0, una tarjeta muestra *n/d*.

### Gráficos

La vista **Gráficos** tiene tres gráficos. El subtítulo de cada gráfico indica la pregunta que responde.

- **Adónde va el coste, por Proveedor padre** (anillo) — el coste total, dividido por el Proveedor de la línea de presupuesto. Un coste sin Proveedor, y un Proveedor que no puede leer, van a *Sin especificar*, de modo que las porciones suman el coste total.
- **Qué Proveedores reciben el dinero** (barras, ordenadas) — el coste total que recibe cada Proveedor efectivo. Se muestran los seis Proveedores más grandes, y el resto se agrupa como *Otros*.
- **Presupuesto, coste y ERP por iniciativa** (barras, ancho completo) — las diez iniciativas con mayor coste, con sus importes de presupuesto, coste y ERP uno al lado del otro.

Haga clic en una entrada de la leyenda de un gráfico para ocultar o mostrar su serie; los totales siguen a las series visibles.

Haga clic en una porción de un anillo, en una barra del gráfico de Proveedores o en una barra del gráfico de iniciativas para limitar la [lista de iniciativas](#build-cost-list) de abajo a las iniciativas que hay detrás.

**Notas de crédito.** El coste real de una línea de coste puede ser negativo. Las tarjetas y las barras usan importes netos. Un anillo omite cada porción cuyo neto es cero o inferior, y una nota debajo enumera esas porciones con sus importes.

### Vista radar {: #build-cost-radar }

Junto a **Gráficos**, la **Vista radar** muestra el mismo informe como dos radares, uno encima del otro. **Tabla** abre la [vista de tabla](#build-cost-table). Cada eje es un valor del campo que elija, y el anillo exterior es la escala.

![Vista radar del coste de ejecución](../assets/img/es/108_ppm_coste_ejecucion_radar.png)

**Adónde va el dinero** (el primer radar) compara los ejes según la medida que elija:

- **Ejes radiales** — los ejes. Elija un campo de Iniciativa con valores únicos, **Proveedor** u **Organización**.
- **Medida** — el número de iniciativas, el importe de **Presupuesto**, de **Coste** o de **ERP**.
- **Series** — los polígonos de colores. Elija **Categoría** o un campo de selección, o un campo calculado de texto, de las líneas de presupuesto y de coste. Cada serie se apila sobre su eje. Haga clic en una entrada de la leyenda para ocultarla o mostrarla; los ejes siguen a las series visibles.
- **Escala** — **Total** (la medida sumada en todos los ejes) o **Subtotal** (el eje mayor).

**Cómo se distribuye** (el segundo radar) usa la misma medida y los mismos polígonos apilados, con sus propias series:

- **Ejes radiales** y **Medida** — compartidos con el primer radar: cambiar uno en cualquiera de los dos cambia ambos.
- **Series** — los polígonos de colores. Elija uno de los campos ofrecidos para los ejes (la misma lista que Ejes radiales).
- **Escala** — la suya propia, **Total** o **Subtotal**.

Haga clic en un nombre de eje, en un polígono o en una barra de un radar para limitar la [lista de iniciativas](#build-cost-list) de abajo a las iniciativas que hay detrás.

Debajo de cada radar, **Mín** y **Máx** indican el eje más bajo y el más alto con su valor, y la **dispersión** es el máximo dividido entre el mínimo. Solo se leen los ejes por encima de cero; los ejes en cero o por debajo se enumeran bajo el radar. Cuando ningún eje está por encima de cero, la dispersión muestra *n/d*.

**Reglas de recuento**

- Los ejes de **Proveedor** usan el Proveedor de cada línea, como en el filtro por Proveedor de arriba: una línea de presupuesto cuenta en su propio Proveedor, y una línea de coste y su importe ERP en su Proveedor efectivo. Nada se cuenta dos veces, así que los ejes suman la medida.
- Los ejes de **Organización** sitúan cada iniciativa bajo una sola Organización, la primera a la que está vinculada.
- **Número de iniciativas** cuenta una iniciativa una vez en cada serie en la que tiene una línea. Una iniciativa con líneas en dos series cuenta en ambas, así que el total apilado puede ser mayor que el número de iniciativas.
- Una línea de coste toma los valores de su línea de presupuesto, y su importe ERP toma los valores de su línea de coste. Una serie de partida de coste sitúa las líneas de presupuesto en *Sin especificar*.

Si hay menos de tres ejes, no se puede dibujar un radar, así que lo sustituyen barras agrupadas, con la misma leyenda y los mismos Mín y Máx.

La vista y los selectores de los dos radares se guardan con el informe, de modo que un informe guardado se reabre en la misma vista. Un campo que ya no existe vuelve a su valor predeterminado. La selección de la leyenda no se guarda.

### Lista de iniciativas {: #build-cost-list }

Debajo de los gráficos y los radares, una lista muestra las iniciativas del informe con su **Presupuesto**, su **Coste** y su **ERP** del año, y sus fechas. El nombre enlaza con la ficha. Haga clic en un elemento de un gráfico o de un radar para filtrar la lista: una etiqueta indica la selección, y su **×** la borra. Haga clic de nuevo en el mismo elemento, o cambie de vista, para borrarla también. La selección no se guarda con el informe.

### Vista de tabla {: #build-cost-table }

**Tabla** enumera las iniciativas del informe, una por fila, con **Nombre**, **ID** y todos los campos del tipo de ficha Iniciativa, en el orden de la página de la ficha. Los campos de coste solo aparecen si puede ver los costes. La tabla se desplaza horizontalmente. La vista se guarda con el informe, y **Restablecer** vuelve a Gráficos.

!!! tip
    El plan de un proyecto (paquetes de trabajo, hitos, tareas y dependencias, con sus referencias externas), los informes de estado, los riesgos y los comentarios de tareas también pueden leerse y mantenerse desde un asistente de IA a través del [servidor MCP](../admin/mcp.md#available-capabilities), con los mismos permisos `ppm.view` / `ppm.manage`. Cada cambio se previsualiza primero; los paquetes de trabajo, tareas, informes y riesgos se eliminan solo aquí.

## Panel de Portafolio

![Panel de Portafolio PML](../assets/img/es/40_ppm_portafolio.png)

La pestaña **Portafolio** (`/ppm?tab=portfolio`) es el tablero principal de PML. Ofrece:

- **Barra de KPI** — El número de iniciativas, su presupuesto total (cuando se le muestran los costes) y cuántas están En camino, En riesgo y Fuera de camino en el cronograma. Las cifras siguen a la cartera: la búsqueda, el subtipo elegido y la sección **Filtros** las limitan a las iniciativas que está consultando
- La cartera interna muestra **Plan** y **Real** en la misma escala trimestral. Si hay una sola fecha, se muestra un marcador. Las fechas exactas se ven según los permisos. La cartera pública muestra el plan.
- **Columna Fechas** — Junto a cada iniciativa, una línea **Plan** con sus trimestres y una línea **Real** con sus fechas reales de inicio y fin, cada una precedida por un punto del color de su barra de Gantt. La línea **Real** aparece solo cuando la iniciativa tiene fechas reales y usted puede verlas. La columna **PM** va a la derecha, antes de **Informe**.

### Agrupación y filtrado

Use la barra de herramientas para:

- **Agrupar por** cualquier tipo de tarjeta relacionada (p. ej., Organización, Plataforma). Una iniciativa relacionada con varias tarjetas de ese tipo —por ejemplo, dos Aplicaciones— aparece en cada uno de sus grupos y cuenta en los totales de cada grupo; la barra de KPI sigue contándola una sola vez
- **Agrupar por** un subtipo de iniciativa (p. ej., Programa), que aparece en una segunda sección del mismo menú, para ver cada programa con todas las iniciativas que tiene por debajo (ver más abajo)
- **Filtrar por subtipo** (Idea, Programa, Proyecto, Épica)
- **Buscar** por nombre de iniciativa
- **Mostrar jerarquía** para anidar las iniciativas de cada grupo bajo su iniciativa padre (ver más abajo)
- **Subagrupar por subtipo** para dividir cada grupo por subtipo (ver más abajo)

Estos ajustes se mantienen en la URL, por lo que al actualizar la página se conserva su vista actual, y un enlace que comparta abre la misma cartera. La cartera también recuerda en su navegador la búsqueda, la agrupación, el subtipo, los ajustes de jerarquía y los filtros, y los restaura cuando vuelve — desde el menú PML o con la flecha de retroceso después de abrir una iniciativa. Un enlace que lleva sus propios ajustes se abre con ellos, y estos pasan a ser los recordados. El icono **Restablecer valores predeterminados** de la barra de título devuelve la cartera a sus valores predeterminados.

#### La sección Filtros

Debajo de la barra de herramientas hay una sección **Filtros**, plegada la primera vez que abre la cartera para que siga a la vista y, después, tal como la dejó la última vez; mientras está plegada, un chip en su encabezado indica cuántos filtros están activos. Despliéguela para acotar la cartera con los mismos filtros que los informes:

- **Tarjetas relacionadas** — conserva las iniciativas vinculadas a las tarjetas que elija, por ejemplo una Organización o una Aplicación. **Incluir subtarjetas** conserva también las iniciativas vinculadas a las tarjetas situadas bajo una tarjeta elegida en su jerarquía
- **Etiquetas** — conserva las iniciativas que llevan las etiquetas que elija
- **Campos** — conserva las iniciativas cuyos propios campos (los atributos del tipo Iniciativa) coinciden con los valores que elija Los campos de una sección que un administrador ha marcado como **Oculto en los filtros** no se muestran, pero el chip **Añadir filtro** al final de la fila los lista, con búsqueda por nombre de campo o de sección; un campo añadido tiene un botón **×** que lo quita junto con sus valores. **Añadir filtro** también ofrece campos de texto, número y fecha —un código que contiene cierto texto, un presupuesto entre dos importes, un rango de fechas— y campos de coste para quienes pueden ver los costes (véase [Añadir campos por los que filtrar](reports.md#add-filter))
- **Partes interesadas** — conserva las iniciativas en las que un rol de parte interesada lo ocupa una de las personas que elija (un selector por rol; **(vacío)** conserva las iniciativas en las que nadie ocupa el rol). Solo se muestra a quienes pueden ver quién está asignado a una tarjeta y lee las asignaciones de hoy (consulte [Filtrar por partes interesadas](reports.md#stakeholder-filter)). Un enlace a la cartera con un filtro de partes interesadas muestra todas las iniciativas a un lector sin ese permiso: el filtro se ignora para él

Los filtros activos se conservan en la URL y se recuerdan junto con el resto de la cartera, de modo que un enlace que comparta abre la misma cartera, y aparecen en la línea de parámetros de una impresión o exportación. Los campos que añadió viajan en el enlace y también se recuerdan. **Limpiar todo** vacía los valores de la sección Filtros, conserva los campos añadidos y deja el resto de la barra de herramientas como está; **Restablecer valores predeterminados** también quita los campos añadidos.

#### Mostrar la jerarquía de iniciativas

Cuando algunas iniciativas de la cartera tienen una iniciativa padre que también está en la cartera, la barra de herramientas ofrece **Mostrar jerarquía**. Al activarla, cada grupo muestra sus iniciativas como un árbol: una iniciativa hija aparece con sangría bajo su padre, el chevrón delante del nombre de un padre pliega o despliega su subárbol, y cada fila muestra su subtipo para que el papel de cada nivel (por ejemplo Programa → Proyecto → Épica) siga siendo visible. **Profundidad de visualización** limita el árbol a sus primeros niveles (*Nivel 1*, *Nivel 2*, … o *Todos los niveles*).

La agrupación sigue siendo la principal: la jerarquía se anida **dentro de cada grupo**, de modo que una iniciativa cuyo padre pertenece a otro grupo aparece como fila de primer nivel de su propio grupo. Los filtros se aplican primero y el árbol muestra lo que queda: cuando la búsqueda o el filtro de subtipo dejan fuera a un padre, sus hijas suben al primer nivel en lugar de conservarse el padre como contexto.

![Cartera PML con la jerarquía visible](../assets/img/es/101_ppm_portafolio_jerarquia.png)

#### Subagrupar por subtipo

**Subagrupar por subtipo** divide cada grupo en un subgrupo por subtipo, en el orden en que los subtipos están definidos en el tipo Iniciativa, con las iniciativas sin subtipo al final. Cada subgrupo tiene su propio encabezado, se contrae por separado y tiene su propia fila de totales; los totales del grupo siguen abarcando todas sus iniciativas. El interruptor no está disponible mientras se muestra la jerarquía, porque el árbol ya abarca todos los subtipos.

#### Agrupar por un subtipo de iniciativa

El menú **Agrupar por** tiene dos secciones: **Tipos de tarjeta relacionados** y **Subtipos de iniciativa**, los subtipos definidos en el tipo Iniciativa. Al elegir un subtipo —por ejemplo **Programa**— se muestra un grupo por cada iniciativa de tipo Programa. El programa da nombre a su grupo y es **solo su encabezado, nunca una fila**; el grupo contiene **todas las iniciativas que tiene por debajo, a cualquier profundidad** y sea cual sea su subtipo, de modo que un programa anidado bajo otro programa es una fila del grupo del programa superior.

La línea final del grupo sustituye a la fila de totales: lleva el nombre del subtipo y muestra el presupuesto, el gasto real y las fechas **propios** del programa o, cuando no tiene los suyos, las cifras **derivadas** de las iniciativas que tiene por debajo, dibujadas con contorno, en discontinuo y en cursiva como se describe en *Acumular cifras en las iniciativas padre*. Las iniciativas sin ningún programa por encima aparecen en **Sin grupo**. Una iniciativa intermedia que usted no puede ver, que está archivada o que un portal no publica **rompe la cadena**: lo que hay por debajo deja de agruparse bajo el programa superior. **Mostrar jerarquía** solo aparece cuando algo se anida por debajo de los hijos directos de un programa, y el filtro de subtipo no ofrece el subtipo de agrupación, porque sus iniciativas son encabezados y no filas.

#### Acumular cifras en las iniciativas padre

Cada iniciativa muestra sus propias cifras siempre que las tenga: las barras de CapEx y OpEx de un padre cubren las líneas de presupuesto y de coste registradas en el padre, y su barra de Gantt sus propias fechas de inicio y fin. Un padre **sin líneas de presupuesto propias** muestra en su lugar el presupuesto de las iniciativas que tiene por debajo, y un padre **sin líneas de coste propias** su gasto real; en ambos casos la barra se dibuja **de contorno** con cifras en cursiva, y su información sobre herramientas indica qué mitad procede de abajo. Un padre **sin fecha de inicio ni de fin** abarca desde el inicio más temprano hasta el fin más tardío de lo que tiene por debajo, dibujado como una barra **discontinua** con trimestres en cursiva. Una información sobre herramientas indica en cada caso cuántas iniciativas abarca. Las tres reglas son independientes —un programa que tiene el presupuesto mientras sus proyectos registran el gasto muestra su propio presupuesto frente al gasto real de estos, y un programa puede tener sus propias fechas y aun así mostrar los costes de sus proyectos— y basta con registrar una línea de presupuesto, una línea de coste o una fecha en el padre para que esa parte vuelva a sus propias cifras. Solo cuentan las iniciativas que usted puede ver y, en un portal, las que el portal publica. Los totales de grupo y la barra de KPI siguen sumando únicamente las líneas registradas, de modo que cada cifra se cuenta una sola vez.

Las cifras derivadas solo existen en el tablero de PML y en las pestañas **Resumen** y **Presupuesto y costes** de la propia iniciativa. Para llevar un total acumulado al inventario, a los informes o a un portal, defina un campo calculado que sume el presupuesto propio de cada nivel a los totales de sus hijas; consulte [Acumular cifras de PML a lo largo de la jerarquía de iniciativas](../admin/calculations.md#rolling-ppm-figures-up-the-initiative-hierarchy). Un cambio de PML en una hija vuelve a ejecutar los cálculos de todas las iniciativas superiores, de modo que el total del padre se actualiza de inmediato.

### Impresión y exportación

La cartera ofrece las mismas acciones en la barra de título que los informes:

- **Imprimir / Guardar como PDF** — el icono de impresora imprime la cartera tal como se ve en pantalla. La barra de pestañas, la barra de filtros y las ventanas emergentes al pasar el ratón se ocultan, la agrupación, el subtipo y la búsqueda activos, así como los filtros de la sección Filtros, se imprimen como una línea compacta de parámetros, y la cuadrícula de cronología deja de recortarse para que todas las columnas quepan en la página. Cuando la jerarquía o la subagrupación están activadas, la línea de parámetros también lo indica, con la profundidad de visualización.
- **Exportar a PowerPoint (.pptx)** — desde el menú **⋮**. La primera diapositiva incluye el título, la marca de tiempo de generación y los filtros activos junto con la cartera con calidad de presentación; las carteras largas continúan en más diapositivas, cortadas solo entre iniciativas, nunca a través de una fila, un encabezado de grupo o una línea de totales.
- **Exportar a Excel (.xlsx)** — también desde el menú **⋮**. Una fila por iniciativa con su grupo, subtipo, jefe de proyecto, fechas de inicio y fin, los tres indicadores de salud, CapEx/OpEx planificado frente a real y la fecha del último informe de estado. Las filas siguen el orden de la pantalla; mientras se muestra la jerarquía, una columna **Padre** indica la iniciativa padre de cada iniciativa. Tres columnas, **Origen del presupuesto**, **Origen de los costes** y **Origen de las fechas**, indican si el presupuesto, el gasto real y las fechas de una fila son los suyos propios o el total de las iniciativas que tiene por debajo. Cuando el tablero está agrupado por un subtipo de iniciativa, la iniciativa que agrupa es la **primera fila de su grupo**, con las cifras que muestra su línea final.

## Vista de detalle de iniciativa

**Inicio real** y **Fin real** son campos incorporados de la tarjeta de iniciativa. Sus valores se pueden modificar o borrar. Quien administra el metamodelo puede cambiar el nombre y la posición de los campos. Las definiciones están protegidas contra la eliminación.

Haga clic en cualquier iniciativa para abrir su página de detalle con siete pestañas:

### Pestaña de visión general

![Pestaña de visión general de la iniciativa](../assets/img/es/41_ppm_resumen.png)

La visión general muestra un resumen de la salud y finanzas de la iniciativa, en una columna en este orden:

- **Descripción** — Se muestra cuando la iniciativa la tiene
- **Línea de tiempo** — Fechas planificadas y reales y dos pistas en la misma escala trimestral, con el anillo de **Finalización** junto a las fechas
- **Resumen de salud** — La fecha del informe, los indicadores de plazo, coste y alcance y tres textos (resumen, logros, próximos pasos) del último informe de estado, según los permisos de visibilidad. **Gestionar** abre el editor de informes de estado para un informe nuevo
- **Gestión de riesgos** — Los riesgos activos (abiertos y en mitigación): mosaicos, un anillo por franja de puntuación cuya leyenda se pulsa para ocultar o mostrar una franja, un gráfico por estado y un mapa de calor compacto. **Gestionar** abre la ventana **Gestionar** en su pestaña **Riesgos**
- **Finanzas** — Presupuesto vs. coste para Total, CapEx y OpEx, con la variación (coste menos presupuesto: verde por debajo del presupuesto, ámbar por encima); se muestra a los lectores que pueden ver costes

Los botones **Gestionar** requieren el permiso de gestión de PML y derechos de edición sobre la ficha. La flecha de retroceso de la página, en la cabecera y en un teléfono, vuelve a la pestaña **Portafolio**.

- **Cifras de abajo** — Cuando la iniciativa no tiene líneas de presupuesto propias, su presupuesto total, sus barras de presupuesto y la variación muestran en su lugar el presupuesto de las iniciativas que tiene por debajo: en cursiva, marcados con una flecha ↳, con la pista del presupuesto de contorno y una información sobre herramientas que indica cuántas iniciativas abarcan. Cuando no tiene líneas de coste propias, su gasto real procede de abajo del mismo modo, con las barras de gasto de contorno. Ambos lados se deciden por separado, y registrar una primera línea propia devuelve ese lado a las cifras propias de la iniciativa.
- **Por debajo de esta iniciativa** — Cuando la iniciativa tiene iniciativas por debajo, una línea bajo las barras de presupuesto indica cuántas son, su presupuesto y su gasto real sumados y el periodo que abarcan sus fechas. Se muestra junto a las cifras propias de la iniciativa y nunca se suma a ellas. Cuando el presupuesto y el gasto real ya proceden ambos de abajo, la línea conserva solo el número y el periodo de las fechas.

### Pestaña de informes de estado

![Pestaña de informes de estado](../assets/img/es/42_ppm_informes_estado.png)

Los informes de estado mensuales rastrean la salud del proyecto a lo largo del tiempo. Cada informe incluye:

| Campo | Descripción |
|-------|-------------|
| **Fecha del informe** | La fecha del período de reporte |
| **Salud del cronograma** | En curso, En riesgo o Fuera de curso |
| **Salud del costo** | En curso, En riesgo o Fuera de curso |
| **Salud del alcance** | En curso, En riesgo o Fuera de curso |
| **Resumen** | Resumen ejecutivo del estado actual |
| **Logros** | Lo que se logró en este período |
| **Próximos pasos** | Actividades planificadas para el próximo período |

Cada uno de los tres textos está limitado a 250 caracteres. El editor muestra un contador y no admite más.

### Pestaña de presupuesto y costos

![Pestaña de presupuesto y costos](../assets/img/es/43_ppm_presupuesto_costes.png)

**Presupuesto planificado** muestra cada línea con las columnas **Año fiscal**, **Categoría** (CapEx u OpEx) y **Proveedor**. Las tablas se desplazan lateralmente cuando son más anchas que la página. Despliegue una línea para ver sus **Partidas de coste** y una partida para ver la **Facturación real**. El ejercicio empieza en el mes indicado en [Configuración](../admin/settings.md#fiscal-year-start).

Introduzca los importes de presupuesto, costes, ERP y facturas sin IVA. Una partida de coste tiene un importe Planificado, un Real y un ERP, cada uno en su propia columna. La facturación real sirve para registrar facturas ya emitidas.

- Las tablas de presupuesto, partidas de coste y facturas solo ofrecen crear, editar y eliminar.
- Añada una partida desde su línea presupuestaria. Las filas antiguas sin presupuesto aparecen en **Costes sin presupuesto**.
- Registre la fecha, la referencia y el importe de la factura. Si una factura cubre varias partidas, anote la parte correspondiente en cada una.
- La partida muestra el coste real, el importe facturado y el pendiente. El pendiente es el coste real menos lo facturado y puede ser negativo. El presupuesto suma las partidas asociadas y muestra subtotales por ejercicio y categoría.
- El presupuesto, el coste real y los gráficos se basan en los importes de presupuesto y costes registrados. Registrar una factura solo cambia las cifras de facturación.

Si hay un proveedor configurado en el presupuesto, aparece en la columna **Proveedor** y las partidas lo heredan y pueden seleccionar un proveedor hijo directo permitido. El campo no se repite entre los campos adicionales. Consulte [Configurar presupuesto y costes](../admin/settings.md#pml-budget-costs) para añadir campos y cálculos.

Si una iniciativa no tiene líneas de presupuesto o partidas propias, la cifra correspondiente puede proceder de iniciativas descendientes visibles. Presupuesto y costes se determinan por separado. Las filas derivadas muestran un guion para costes vinculados y facturación. Los totales actualizan `costBudget`, `costActual` y `costErp` (**Coste ERP**) en la tarjeta de iniciativa. Si hay partidas PML, esos campos son de solo lectura.

#### Totales

Una franja en la parte superior de la pestaña resume el dinero de la iniciativa a lo largo de toda su vida:

- **Presupuesto total** y **Coste total** — los importes registrados en Presupuesto planificado y Partidas de coste. Haga clic en **Presupuesto total** para ver presupuesto, coste y variación divididos por **CapEx** y **OpEx**.
- **Variación** — coste menos presupuesto, con su porcentaje sobre el presupuesto. Es verde mientras el coste esté por debajo del presupuesto y ámbar por encima. La visión general y el informe de la iniciativa muestran la misma cifra.
- **Total facturado** y **Pendiente de facturar** — lo facturado y el coste aún no facturado, cada uno como porcentaje del coste total. Cuentan todas las partidas de coste, incluidos los costes sin presupuesto, por lo que pueden superar el pie de Presupuesto planificado.

Una segunda fila ofrece una **estimación de valor ganado**, calculada a partir de la finalización de la iniciativa (sus paquetes de trabajo) y de los totales anteriores. Cada mosaico tiene una **(i)** con la fórmula y un ejemplo resuelto con las cifras de la propia iniciativa:

- **EV** (valor ganado) = Finalización × Presupuesto
- **CPI** (rendimiento de coste) = EV ÷ Coste. Por debajo de 1, el gasto va por delante del trabajo realizado; por encima de 1, va por detrás.
- **EAC** (estimación a la finalización) = Presupuesto ÷ CPI
- **Desviación a la finalización** = EAC − Presupuesto. Positivo significa un sobrecoste previsto (ámbar), negativo un ahorro previsto (verde). Tiene el mismo signo que la Variación; la gestión clásica del valor ganado lo escribe al revés.

Son estimaciones: la finalización no es un valor contable y usan totales de toda la vida del proyecto, por lo que no siguen el ejercicio fiscal. Sin paquetes de trabajo, sin coste o sin presupuesto, los mosaicos muestran **n/d**.

#### Coste por Proveedor

Debajo de la franja, tres gráficos muestran a dónde va el dinero:

- **¿A dónde va el coste, por Proveedor padre?** — un donut del Coste total según el Proveedor de la línea presupuestaria. Los seis mayores tienen su propio sector; el resto se agrupa como **Otros**; el centro muestra el total de los sectores visibles.
- **¿Qué Proveedores reciben el dinero?** — barras del Coste total según el Proveedor de cada partida de coste (el Proveedor hijo cuando hay uno seleccionado), coloreadas como su Proveedor padre en el donut. Los diez mayores tienen su propia barra.
- **¿Facturamos a medida que gastamos?** — una barra **Coste** y otra **Facturado**, cada una apilada por Proveedor, frente a una línea discontinua en el Presupuesto total. Una factura cuenta para el Proveedor de su partida de coste.

Haga clic en una entrada de la leyenda para ocultar o mostrar ese Proveedor; los totales siguen lo que se muestra. Un coste sin Proveedor se muestra como **Sin especificar**, y un Proveedor que no tiene permiso para ver como **Proveedor no visible**, sin su nombre, de modo que los gráficos siguen sumando el Coste total. Un Proveedor cuyo coste neto es cero o negativo (por ejemplo, tras una nota de abono) se lista bajo el gráfico en lugar de dibujarse. Cuando no hay ningún Proveedor configurado para los presupuestos, los dos primeros gráficos se sustituyen por una nota.

Cuando la iniciativa no tiene partidas de coste propias y su coste procede de las iniciativas subordinadas, el Total facturado y los tres gráficos usan también sus facturas y Proveedores.

La franja y los gráficos aparecen también en la ventana **Gestionar** que la página de la ficha abre en los costes.

### Pestaña de gestión de riesgos

![Pestaña de gestión de riesgos](../assets/img/es/44_ppm_gestion_riesgos.png)

El registro de riesgos rastrea los riesgos de la iniciativa. Cada riesgo tiene:

| Campo | Descripción |
|-------|-------------|
| **Título** | Breve descripción del riesgo |
| **Descripción** | El riesgo completo |
| **Probabilidad** | Puntuación de probabilidad (1–5) |
| **Impacto** | Puntuación de impacto (1–5) |
| **Puntuación de riesgo** | Calculado automáticamente como probabilidad × impacto |
| **Estado** | Abierto, En mitigación, Mitigado, Cerrado o Aceptado |
| **Mitigación** | Acciones de mitigación planificadas |
| **Responsable** | Usuario responsable de gestionar el riesgo |

Una franja de resumen sobre la cuadrícula muestra el **Total de riesgos**, el número de riesgos en estado **Abierto** y los **Riesgos altos**.

#### La cuadrícula de riesgos

Los riesgos se listan en una cuadrícula construida como el [Inventario](inventory.md) y el [Registro de riesgos](risks.md#cuadricula-del-registro). El texto nunca se corta: cada fila muestra el título del riesgo en negrita con su **descripción completa** debajo, y la **mitigación completa**, ocupando tantas líneas como necesiten. Las direcciones web de la descripción y de la mitigación son clicables.

| Columna | Muestra |
|---------|---------|
| **Riesgo** | El título, con la descripción debajo |
| **Puntuación de riesgo** | La puntuación como chip de color, con *probabilidad × impacto* al lado (por ejemplo **20** *4 × 5*) |
| **Estado** | El chip de estado |
| **Responsable** | El responsable del riesgo, o un guion |
| **Mitigación** | La mitigación planificada, o un guion |
| *(botones)* | **Editar** y **Eliminar** |

**Probabilidad** e **Impacto** también están disponibles como columnas independientes; están ocultas por defecto: actívelas en la pestaña **Columnas** del panel de filtros.

- **Ordenar** — haga clic en un encabezado de columna. Mientras no elija su propio orden, la puntuación más alta aparece primero.
- **Filtrar una columna** — use los filtros de los encabezados, como en las demás cuadrículas.
- **Fijar una columna** — haga clic en la chincheta de su encabezado para mantenerla en el borde izquierdo al desplazarse lateralmente; haga clic de nuevo para liberarla.
- **Reordenar columnas** — arrastre el encabezado de una columna.
- **Redimensionar una columna** — arrastre el borde derecho de un encabezado, o haga doble clic en él para ajustarlo al contenido; **Restablecer** → **Restablecer anchos** en la pestaña **Columnas** devuelve todas las columnas a su ancho predeterminado. Una celda cuyo texto está cortado muestra todo al pasar el cursor por encima; las columnas **Riesgo**, **Responsable** y **Mitigación** se ajustan en varias líneas en su lugar.
- **Menú de celda** — haga clic derecho en una celda (pulsación larga en dispositivos táctiles) para abrir el mismo menú contextual que en las demás cuadrículas.

#### Panel de filtros

El panel de la izquierda tiene dos pestañas:

- **Filtros**
    - **Buscar** — busca en el título, la descripción, la mitigación y el responsable.
    - **Estado** — marque uno o varios chips de estado.
    - **Puntuación de riesgo** — los rangos de puntuación **Alto** (15 o más), **Medio** (de 6 a 14) y **Bajo** (menos de 6).
    - **Responsable** — los responsables presentes en la lista, más **Sin responsable**.
    - **Borrar todos los filtros** restablece todos los filtros a la vez.
- **Columnas** — la lista **Orden de columnas** (arrastre una fila para mover una columna, use su chincheta para fijarla, **Restablecer orden** para recuperar el orden predeterminado) y la lista **Columnas visibles** para mostrar u ocultar columnas, con **Seleccionar todo** para mostrar todas las columnas. La columna Riesgo y los botones se muestran siempre. Cuando las columnas visibles difieren de las predeterminadas, **Restablecer** vuelve a ellas: todas las columnas excepto Probabilidad e Impacto.

El panel se contrae en un carril estrecho, que muestra cuántos filtros están activos, y su borde se puede arrastrar para cambiar su tamaño. En un teléfono, el panel es un cajón que se abre con el botón de filtro de la barra de herramientas.

#### Barra de herramientas

La barra de herramientas muestra cuántos riesgos hay en la lista y ofrece:

- **Agrupar por** — agrupa las filas por **Estado**, **Responsable** o **Rango de puntuación**.
- **Exportar** — descarga los riesgos que se muestran como `.xlsx` (ver más abajo).
- **Importar** — carga riesgos desde un `.xlsx` (ver más abajo).
- **Agregar riesgo** — abre el diálogo para registrar un riesgo nuevo.

El orden, las columnas fijadas, el orden de columnas, el ancho de las columnas, las columnas visibles, el ancho del panel y la agrupación se recuerdan en su navegador.

#### Exportar riesgos a Excel

**Exportar** descarga los riesgos que la cuadrícula muestra en ese momento —tras los filtros del panel y en el orden de la cuadrícula— como un `.xlsx` con una fila por riesgo y las columnas **ID del riesgo**, **Título del riesgo**, **Descripción**, **Probabilidad**, **Impacto**, **Puntuación de riesgo**, **Estado**, **Responsable** y **Mitigación**. El archivo es también un archivo de importación válido: exporte, edite en Excel y vuelva a importarlo.

#### Importar riesgos desde Excel {: #importing-risks }

**Importar** carga un `.xlsx` para añadir o actualizar los riesgos de la iniciativa. **Descargar plantilla**, en el diálogo, proporciona un libro con los encabezados correctos y una fila de ejemplo.

- Una fila con un **ID del riesgo** procedente de una exportación **actualiza** ese riesgo, y solo los campos que han cambiado.
- Una fila **sin ID del riesgo** **crea** un riesgo nuevo.
- Un ID del riesgo que la iniciativa no tiene, o uno usado dos veces en el archivo, provoca el **rechazo** de la fila.
- Los riesgos que no aparecen en el archivo no se tocan: **la importación nunca elimina nada**.

Antes de escribir nada, una vista previa muestra cada fila como **Nuevo**, **Actualización** (con los campos que cambian), **Sin cambios** o **Rechazado** (con el motivo), y cuenta las advertencias. Las filas rechazadas se omiten; el botón importa los demás cambios. Después, un resultado indica cuántos riesgos se crearon, se actualizaron y fallaron.

| Columna | Regla |
|---------|-------|
| **Título del riesgo** | Obligatorio |
| **Probabilidad**, **Impacto** | Un número entero del 1 al 5. En blanco significa 3 en una fila nueva y deja el valor sin cambios en una actualización |
| **Estado** | Abierto, En mitigación, Mitigado, Cerrado o Aceptado. En blanco significa Abierto en una fila nueva y deja el estado sin cambios en una actualización |
| **Responsable** | Se asocia por correo electrónico y luego por nombre. Un responsable que no coincide con nadie, o con varias personas, genera una advertencia: la fila se importa igualmente y el responsable no se modifica |
| **Descripción**, **Mitigación**, **Responsable** | Una celda en blanco vacía el campo en una actualización |
| **Puntuación de riesgo**, cualquier otra columna | Se ignora: la puntuación siempre se calcula |

Las columnas se reconocen por su encabezado en su idioma o en inglés. Una columna que el archivo omite queda sin cambios en cada riesgo que se actualiza.

### Pestaña de tareas

![Tablero de tareas PML](../assets/img/es/45_ppm_tablero_tareas.png)

El gestor de tareas admite vistas de **tablero Kanban** y **lista** con cuatro columnas de estado:

- **Por hacer** — Tareas aún no iniciadas
- **En progreso** — Tareas en las que se está trabajando actualmente
- **Hecho** — Tareas completadas
- **Bloqueado** — Tareas que no pueden avanzar

Las tareas se pueden filtrar y agrupar por elemento de Estructura de Desglose del Trabajo (WBS). Al agrupar, cada paquete de trabajo aparece como un grupo —incluido uno que aún no contiene tareas, que muestra una indicación y un botón **Agregar tarea** que abre el diálogo de tarea con ese paquete preseleccionado—. Los hitos aparecen solo cuando contienen una tarea. Arrastre y suelte tarjetas entre columnas para actualizar el estado. Cada tarea admite:

- Una descripción, cuyo campo en el diálogo de la tarea crece mientras escribe — hasta 16 líneas, luego se desplaza
- Niveles de prioridad (Crítica, Alta, Media, Baja)
- Responsable (con notificación al asignar)
- Fechas de inicio y vencimiento
- Etiquetas para categorizar
- Comentarios para la discusión
- Una **referencia externa** (véase más abajo)

#### Referencia externa {: #external-reference }

Los equipos suelen mantener aquí la estructura del proyecto y la ejecución detallada en otra herramienta — Jira, Microsoft Planner, Azure DevOps o similar. Una tarea o un paquete de trabajo puede apuntar al elemento que lo gestiona allí: en su diálogo, rellena **Enlace externo** con la dirección web del elemento (debe empezar por `http://` o `https://`) y, opcionalmente, **Nombre visible** con una etiqueta corta como `PROJ-123`. Un nombre visible requiere un enlace; para quitar la referencia, vacía ambos campos (vaciar solo el enlace también borra el nombre). Mientras el enlace sea válido, el botón al final del campo lo abre en una pestaña nueva.

La referencia se muestra como un enlace que se abre en una pestaña nueva: en la tarjeta de una tarea del tablero y en la columna **Referencia** del [diagrama de Gantt](#gantt-tab) — el nombre visible si lo hay, un icono de enlace en caso contrario (pasa el cursor para ver la dirección). Al hacer clic se abre el elemento sin abrir la tarea.

El enlace abre el elemento externo en una pestaña nueva. Turbo EA no lee ni actualiza ese elemento. El enlace no aparece en el [informe de iniciativa](#initiative-report) impreso ni en portales web.

Los filtros de visualización (modo de vista, filtro WBS, alternancia de agrupación) se mantienen en la URL entre actualizaciones de página.

### Pestaña Gantt {: #gantt-tab }

![Diagrama de Gantt PML](../assets/img/es/46_ppm_gantt.png)

El diagrama de Gantt visualiza el cronograma del proyecto con:

- **Paquetes de trabajo (WBS)** — Elementos jerárquicos de estructura de desglose del trabajo con fechas de inicio/fin
- **Tareas** — Barras de tareas individuales vinculadas a paquetes de trabajo
- **Hitos** — Fechas clave marcadas con indicadores de diamante
- **Barras de progreso** — Porcentaje de finalización visual. Una tarea no tiene porcentaje propio: su relleno sigue su estado — **Por hacer (0%)**, **En progreso (50%)**, **Hecho (100%)**. Haga clic en el chip de porcentaje de una tarea para abrir un control deslizante cuyas tres posiciones llevan el nombre de esos estados; elegir una posición cambia el estado, y arrastrar el relleno en la barra de la tarea hace lo mismo. Un paquete de trabajo hoja tiene un control deslizante libre en pasos del 5%. Los paquetes de trabajo que tienen paquetes de trabajo hijos **o tareas** muestran un chip de solo lectura cuyo valor se calcula automáticamente a partir del subárbol.
- **Marcas trimestrales** — Cuadrícula de cronograma para orientación

Interactúa con el diagrama de Gantt:

- **Haz clic en el encabezado de una columna** (Título, %, Responsable, Fecha de inicio, Fecha de fin o Referencia) para ordenar la lista por ella: ascendente en el primer clic, descendente en el segundo y de vuelta al orden previsto en el tercero. Una flecha junto al encabezado muestra la ordenación activa. Los elementos se ordenan entre sus hermanos, de modo que un paquete de trabajo o una tarea anidados permanecen bajo su padre. Los elementos sin responsable, sin fecha propia o sin referencia externa van al final en ambos sentidos, y la fila **+** se queda abajo. Referencia se ordena por lo que muestra la columna: el nombre visible o, si no lo hay, la dirección. La elección se recuerda en tu navegador. En un teléfono, donde solo se muestran Título y %, solo se pueden ordenar esas dos
- **Haz clic en un enlace de la columna Referencia** para abrir la [referencia externa](#external-reference) del paquete de trabajo o de la tarea en una pestaña nueva. El clic no abre el diálogo del elemento ni inicia un arrastre. La columna no se muestra en un teléfono
- **Arrastra una fila de la lista de tareas** para reordenarla: suéltala encima o debajo de otra fila para colocarla ahí, o sobre un paquete de trabajo para moverla dentro, al final. Si la sueltas justo debajo de un paquete de trabajo abierto, pasa a ser el primer elemento de ese paquete; si la sueltas sobre una tarea, queda justo después de esa tarea. Los paquetes de trabajo siempre quedan por encima de las tareas que comparten su padre, así que una tarea soltada junto a un paquete de trabajo pasa al principio de las tareas de ese padre. Un hito no puede contener otros elementos. Mientras la lista esté ordenada por el encabezado de una columna, quita primero la ordenación.
- **Selector de escala** — Elige entre Día, Semana, Mes, Trimestre y Año; la elección se recuerda en tu navegador
- **Botones de zoom +/−** — Avanza un nivel a la vez por las mismas cinco escalas
- **Puntos en los extremos de las barras** — Arrastra desde el punto derecho de una barra hasta el punto izquierdo de otra para crear una dependencia «finish-to-start». Funciona entre paquetes de trabajo y tareas en cualquier combinación. Los ciclos se rechazan automáticamente. **Haz doble clic en una flecha** para eliminarla.
- **La fila +** al final de la lista pregunta qué crear —un paquete de trabajo, un hito o una tarea—, de modo que una tarea escrita ahí aparece en la pestaña de tareas.

### Pestaña de detalles de tarjeta

La última pestaña muestra la vista completa de detalle de la tarjeta, incluyendo todas las secciones estándar.

En **Costes y cronograma**, la **Línea de tiempo** va primero, con la **Finalización** junto a las fechas planificadas y reales permitidas. **Presupuesto** y **Coste real** van lado a lado con una barra de **Presupuesto total**, para los lectores que pueden ver costes. El **Resumen de salud** y la **Gestión de riesgos** siguen, como en la pestaña de visión general. Consulte [Resumen de la iniciativa](card-details.md#initiative-summary-initiative-cards).

### Informe de la iniciativa {: #initiative-report }

![Informe de la iniciativa de PML](../assets/img/es/103_ppm_informe_iniciativa.png)

La impresión presenta las fechas visibles, planificadas y reales, la jerarquía desplegada y los subtotales por ejercicio. El total facturado de la iniciativa se muestra según los permisos.

El botón **Informe** en la cabecera de la iniciativa, junto al chip del subtipo (un icono en un teléfono), abre el **Informe de la iniciativa**: una página de solo lectura que reúne lo que muestran las pestañas, maquetada como los demás informes, con el nombre de la iniciativa como título y una flecha para volver a la iniciativa. Los chips de **Secciones** de la barra de herramientas muestran u ocultan cada sección; la primera vez se muestran todas, y su elección se recuerda en su navegador:

| Sección | Qué muestra |
|---------|-------------|
| **Resumen** | Mosaicos de **Presupuesto total**, **Coste total**, **Variación** (coste menos presupuesto) y **Finalización**; el **Resumen de salud** con las tres valoraciones del último informe de estado, en color y en palabras, su fecha de informe y sus textos; las barras de **Finanzas** para Total, CapEx y OpEx; el recuadro **Línea de tiempo** con las fechas planificadas y reales visibles, el subtipo y el estado de la iniciativa; y la descripción. Las cifras tomadas de las iniciativas subordinadas van marcadas, con una nota que las explica |
| **Informes de estado** | El último informe completo, con sus valoraciones, y después los informes anteriores en una tabla con la fecha, el autor y las valoraciones de salud |
| **Presupuesto y costes** | La misma franja de totales que la pestaña (Presupuesto total, Coste total, Variación, Total facturado, Pendiente de facturar y la estimación de valor ganado), con la tabla CapEx / OpEx debajo, y los tres gráficos **Coste por Proveedor** con todas las entradas de la leyenda; después la jerarquía desplegada **Presupuesto planificado → Partidas de coste → Facturación real**, con subtotales por ejercicio |
| **Gestión de riesgos** | Mosaicos de **Total de riesgos**, **Abierto** y **Riesgos altos**; el **Mapa de calor de riesgos** de probabilidad frente a impacto, con cada celda coloreada por franja de puntuación y mostrando cuántos riesgos contiene, junto a un recuento **Por estado**; después, cada riesgo con su puntuación (y probabilidad × impacto), su estado, su responsable, su descripción completa y su mitigación completa, con la puntuación más alta primero |
| **Tareas y cronograma** | Una tabla de paquetes de trabajo, cada uno con sus tareas debajo, y a continuación las tareas sin paquete de trabajo, junto a una línea de tiempo en escala trimestral: una barra para cada paquete de trabajo, rellena según su avance, una barra para cada tarea en el color de su estado, un rombo para un hito (como en el diagrama de Gantt), un punto para un elemento con una sola fecha y una línea para hoy cuando cae dentro del intervalo. Cada fila muestra además su progreso o estado y su prioridad, y una leyenda explica las marcas |

Para imprimir el informe o guardarlo como PDF, use el botón **Imprimir / Guardar como PDF** de la barra de título, como en todos los informes; abre el cuadro de diálogo de impresión del navegador, o la hoja de impresión de Safari en un iPhone o iPad, donde también puede guardarlo como PDF. La página se imprime en horizontal, sin la barra de herramientas ni la navegación de la aplicación, con sus gráficos a tamaño de impresión, y una línea bajo el título indica el subtipo, el estado de la iniciativa, las fechas de inicio y fin y cuándo se imprimió el informe. Una sección sin nada registrado lo indica.

Para llevar el informe a una presentación, elija **Exportar a PowerPoint (.pptx)** en el menú **⋮** de la barra de título. La presentación comienza con una diapositiva de título con el nombre de la iniciativa, la fecha en que se generó y su subtipo, estado y fechas de inicio y fin. Cada sección mostrada en la página sigue en su propia diapositiva, encabezada por el nombre de la sección, como una imagen de la sección tal como usted la ve; una sección larga continúa en más diapositivas («Presupuesto y costes — Página 2 / 3»), y una tabla que continúa repite su fila de encabezado. La presentación sigue los chips de **Secciones**: una sección que haya ocultado, o una sin nada registrado, se omite. Mientras se genera la presentación, el botón del menú muestra un indicador de carga; si la exportación falla, un mensaje lo indica y puede volver a intentarlo.

Para entregar un **informe de riesgos**, muestre solo **Gestión de riesgos**.

## Estructura de Desglose del Trabajo (WBS)

La WBS proporciona una descomposición jerárquica del alcance del proyecto:

- **Paquetes de trabajo** — Agrupaciones lógicas de tareas con fechas de inicio/fin y seguimiento de finalización
- **Hitos** — Eventos significativos o puntos de finalización
- **Jerarquía** — Relaciones padre-hijo entre elementos WBS
- **Referencia externa** — Un enlace opcional al elemento que gestiona el paquete de trabajo en otra herramienta como Jira o Planner, con un nombre visible opcional; se define en el diálogo del paquete de trabajo y se muestra en la columna Referencia del Gantt. Solo un enlace, nunca sincronizado; véase [Referencia externa](#external-reference)
- **Auto-finalización** — La finalización se calcula automáticamente a partir de las tareas del subárbol de un paquete de trabajo: cada tarea cuenta como 0% (Por hacer, Bloqueado), 50% (En progreso) o 100% (Hecho), ponderada por su duración en días (un día cuando falta una fecha), y luego se acumula recursivamente hasta los elementos padre. Un paquete de trabajo sin ninguna tarea por debajo conserva el valor escrito a mano. La media de los paquetes de trabajo de nivel superior es el progreso general de la iniciativa: el número de la pestaña de visión general y la variable `ppm.completion` que un [campo calculado](../admin/calculations.md#ppm-data-on-initiative-cards) puede mostrar en la ficha y en un portal

## Integración con los detalles de la ficha

Cuando PML está activado, las fichas de **Iniciativa** muestran una pestaña **PML** como última pestaña en la [vista de detalle de la ficha](card-details.md). Al hacer clic en esta pestaña, se navega directamente a la vista detallada PML de la iniciativa (pestaña Resumen). Esto proporciona un punto de acceso rápido desde cualquier ficha de Iniciativa a su página de proyecto PML completa.

A la inversa, la pestaña **Detalles de la ficha** dentro de la vista detallada PML de la iniciativa muestra las secciones estándar de la ficha sin la pestaña PML, evitando la navegación circular.

## Permisos { #permissions }

| Permiso | Descripción |
|---------|-------------|
| `ppm.view` | Ver el panel de PML, diagrama de Gantt e informes de iniciativas, y leer las tarjetas de iniciativa. Concedido a todos los roles por defecto |
| `ppm.manage` | Crear y gestionar informes de estado, tareas, presupuestos, partidas de coste, riesgos y elementos WBS, en las iniciativas donde los permisos de ficha que se indican abajo también lo permitan. Concedido a los roles Admin y PPM Manager |
| `reports.ppm_dashboard` | Ver el panel del portafolio PML. Concedido a todos los roles por defecto |

Se aplican dos capas. El permiso de aplicación abre una función; el permiso de ficha indica en qué iniciativas se aplica. Una ficha que no puede leer no existe para usted.

- **Gestionar** informes de estado, riesgos, tareas y el Gantt exige `ppm.manage` **y** derechos de edición sobre la ficha (`inventory.edit` o un rol de parte interesada con **card.edit**).
- Los costes (líneas de presupuesto, partidas de coste, facturas) se escriben con `ppm.manage` **y** derechos de edición de costes sobre la ficha (`costs.edit` o un rol de parte interesada con **card.edit_costs**), y los costes deben poder verse.
- Un usuario sin acceso a los costes (`costs.view`, o un rol de parte interesada con **card.view_costs**) no ve **ningún importe** en la iniciativa: las filas, descripciones, años, proveedores y fechas permanecen, mientras que los importes, totales, subtotales, acumulados y valores personalizados calculados o numéricos se omiten. La pestaña **Presupuesto y costes** se oculta, sin mensaje, y la cartera no muestra cifras. El informe Coste de construcción solo lista las iniciativas cuyos costes puede ver.
- Las rutas de facturas responden «no encontrado» (404) a un usuario sin acceso a los costes.
- Moderar (editar o eliminar) los comentarios de otras personas exige derechos de edición sobre la ficha.
- Los botones Gestionar de la iniciativa siguen estos derechos, y el botón **Gestionar** de costes en la página de la ficha exige `ppm.manage` y derechos de edición de costes: un usuario que solo ve los costes no lo ve.

| Función | Permisos necesarios |
|---|---|
| Ver la ficha (datos generales) | `card.view` |
| Ver los costes de la ficha | `card.view` + `view_costs` |
| Ver PML sin costes (informes de estado, riesgos, tareas, Gantt) | `card.view` + `ppm.view` |
| Ver los costes de PML (presupuesto, partidas de coste, facturas, importes) | `card.view` + `view_costs` + `ppm.view` |
| Editar los datos de la ficha | `card.view` + `card.edit` |
| Editar PML sin costes | `card.view` + `card.edit` + `ppm.view` + `ppm.manage` |
| Editar los costes de PML | `card.view` + `view_costs` + `edit_costs` + `ppm.view` + `ppm.manage` |
| Generar el informe de costes | `ppm.view`; solo lista fichas con `card.view` + `view_costs` |
| Abrir las páginas de PML | `ppm.view` |

`view_costs` es `costs.view` o **card.view_costs**; `edit_costs` es `costs.edit` o **card.edit_costs**. En Aplicaciones y Componentes de TI, las partidas de coste anuales se editan con `card.view` + `view_costs` + `edit_costs`, sin permiso de PML.

El rol de parte interesada **Controlador de costes** lee la iniciativa y sus informes de estado, riesgos y Gantt, y edita únicamente los costes; asigne a sus titulares el rol de aplicación **PPM Manager**. Un Responsable o un Director de proyecto TI sigue gestionando la iniciativa y sus costes. **En presupuesto** en la cronología protegida también exige visibilidad de los costes.
