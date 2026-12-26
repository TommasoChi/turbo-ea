# Diagramas ArchiMate

El editor **ArchiMate** dibuja diagramas [ArchiMate 3](https://pubs.opengroup.org/architecture/archimate3-doc/) sobre sus fichas: usted coloca elementos de la notación estándar (Business Process, Application Component, Node, etc.), los conecta con las relaciones que permite el lenguaje y, si lo desea, vincula cada elemento a una ficha de su inventario. Un diagrama se guarda como un **ArchiMate Model Exchange File** (el formato XML de The Open Group, versión 3.1), de modo que puede intercambiarse con otras herramientas ArchiMate.

El módulo está desactivado de forma predeterminada. Cuando está activado, sus permisos determinan qué diagramas puede abrir o editar. La publicación y la incrustación no están disponibles.

La primera fila muestra el nombre del diagrama, **Colores de fichas**, **Mostrar en la ficha** y **Sincronizar**. La segunda contiene las herramientas de dibujo, el zoom, la exportación SVG y el panel de propiedades. **Cuadrícula de puntos** muestra u oculta la cuadrícula de fondo. Su navegador recuerda esta elección para cada diagrama.

## Activar el módulo

1. Abra **Admin → Configuración** y busque la tarjeta **Diagramas ArchiMate** (junto a los demás interruptores de módulos).
2. Actívela. La tarjeta muestra **ArchiMate está activado**.
3. Puede desactivarla en cualquier momento. Los diagramas se conservan; mientras el módulo está desactivado las páginas son inaccesibles y quien siga un enlace directo ve el marcador estándar de «módulo desactivado».

## Abrir un diagrama

Mientras el módulo está activado, los diagramas ArchiMate se crean y se abren desde la página **Diagramas** y desde la pestaña **Recursos** de cualquier ficha a la que hagan referencia. `/admin/architectureStudio` sigue siendo la lista de sus diagramas ArchiMate, donde puede crearlos, abrirlos y eliminarlos; hace falta un permiso sobre al menos una capa ArchiMate y el módulo activado. En el editor, **Atrás** vuelve a la página de la que venía.


### Comprobar la versión de ArchiMate

Junto al nombre del diagrama aparece **ArchiMate 3.2**. Esta etiqueta identifica las reglas de modelado del diagrama y también aparece en una vista filtrada de solo lectura. Los diagramas existentes usan 3.2. La versión queda fija tras la creación, incluso si un administrador cambia de catálogo. El formato XML de intercambio sigue siendo 3.1.

![ArchiMate 3.2](../assets/img/es/122_archimate_editor_version.png)

## Su primer diagrama

Para partir de un paisaje existente, abre el [informe de dependencias](reports.md) o la sección Dependencias de una tarjeta. **Crear diagrama ArchiMate nativo** toma las tarjetas y relaciones revisadas y las abre en el editor en sus posiciones de la vista de dependencias. Una forma elegida durante la creación solo se aplica a este diagrama. Los cambios posteriores en las asignaciones no modifican sus formas ni relaciones guardadas.

Al crear un diagrama nativo desde la galería, Architecture Studio, un entregable o las dependencias, **Versión de ArchiMate** comienza en **3.2**. **4.0** está deshabilitada hasta que esté disponible el editor 4.0.

![ArchiMate 3.2 / 4.0](../assets/img/es/121_archimate_crear_version.png)

1. En Architecture Studio, seleccione **Nuevo diagrama ArchiMate**, introduzca un **Nombre**, mantenga **3.2** y elija un [punto de vista](#viewpoints). Elija la plantilla **vacía** o uno de sus ejemplos para abrir el editor.
2. **Suelte elementos.** La paleta enumera los tipos de elemento agrupados por capa (Estrategia, Negocio, Aplicación, Tecnología, Física, Motivación, Implementación y migración, Otros). Arrastre una entrada al lienzo o use el teclado: sitúese en una entrada y pulse **Enter** o **Space** para soltar el elemento en el centro del área visible. Un elemento nuevo abre su nombre para editarlo de inmediato.
3. **Dibuje una relación.** Seleccione un elemento: el panel contextual que lo rodea ofrece entradas **Dibujar** *relación*. Elija una y haga clic en el elemento de destino. Solo pueden conectarse los pares que permite la tabla de relaciones de ArchiMate: una entrada se ofrece únicamente si el lenguaje admite esa relación desde este elemento hacia algún tipo de elemento, y se rechaza un destino que la tabla no permite. Seleccione una conexión para cambiar su **tipo de acceso** (en Access) o su dirección (en Association).
4. **Vincule un elemento a una ficha.** Seleccione el elemento y use el panel contextual:
    - **Vincular a una ficha** abre un selector limitado a los tipos de ficha que corresponden a este tipo de elemento (consulte [La asignación](#mapping)).
    - **Crear una ficha** pide un tipo de ficha y un nombre, crea la ficha y la vincula en un solo paso.
    - **Abrir la ficha vinculada** y **Desvincular la ficha** aparecen cuando hay una ficha vinculada.

    Los vínculos son siempre explícitos. Soltar un elemento **nunca** crea una ficha, y quitar un elemento del diagrama (**Quitar del diagrama**) **nunca** elimina una ficha. Al guardar, el conjunto de fichas a las que se vincula el diagrama se sincroniza, como en los demás diagramas.
5. **Guarde.** El editor guarda por sí solo tres segundos después del último cambio; el botón **Guardar** guarda al instante. El estado muestra *Guardando…*, *Guardado* o *Cambios sin guardar*.

!!! warning "Un guardado fallido sigue visible"
    Si falla un guardado, el error permanece visible con un botón **Reintentar**, el diagrama sigue marcado como sin guardar y no se descarta nada en silencio. Salir de la página (cerrar la pestaña, usar el botón Atrás del navegador o abrir otra página de la aplicación) con cambios sin guardar o fallidos pide confirmación antes.

## Dar formato a formas y relaciones

Seleccione una forma y abra sus propiedades. **Color del borde** cambia el contorno independientemente del relleno. En **Texto**, elija una fuente, un tamaño entre 8 y 48 px y un color de texto. Combine la alineación horizontal y vertical para situar el nombre. El editor conserva el nombre completo aunque solo quepa una parte. Cada aparición del mismo elemento puede tener su propio estilo.

![Propiedades del objeto con borde, color de texto y alineación](../assets/img/es/118_archimate_estilo_objeto.png)

Seleccione una relación para establecer el **Color de línea**, incluida la punta de flecha. Arrastre su nombre para mover el texto sin cambiar la línea ni sus extremos. Pulse **Esc** para cancelar el arrastre. Cuando el nombre tenga el foco, use las flechas para moverlo en pasos pequeños. Haga doble clic para editarlo.

Haga clic derecho en la línea o su nombre y elija **Horizontal** o **Vertical**. Las mismas opciones aparecen en el panel de propiedades tras un clic. Una relación sin nombre necesita primero un nombre. **Centrar nombre** elimina el desplazamiento y conserva la orientación. **Recta** y **Ortogonal** solo cambian el trazado.

![Propiedades de relación con un nombre vertical desplazado](../assets/img/es/119_archimate_nombre_relacion.png)

Al seleccionar varias formas o relaciones, **Mixto** indica valores diferentes. Solo se aplican a la selección los ajustes que cambie. **Restablecer estilo** recupera la apariencia predeterminada y conserva el trazado y el nombre local.

## Revisar cambios del inventario con Sincronizar

Use **Sincronizar** para comparar el diagrama guardado con el inventario y las asignaciones actuales. El editor guarda primero los cambios pendientes y pausa la edición durante la revisión. Una forma o línea atenuada puede indicar un vínculo ausente o una diferencia. Si falla la comprobación del inventario, elija **Repetir comprobación del inventario** antes de decidir los cambios.

La revisión se abre con todas las propuestas desmarcadas. Seleccione los cambios deseados.

| Grupo | Qué ocurre al confirmar |
|---|---|
| Inventario → diagrama | **Actualizar nombre** copia el nombre actual de la ficha en la forma seleccionada. La ficha y las demás apariciones conservan sus nombres. |
| Asignación → diagrama | Actualiza una forma o relación según la asignación actual. Elija un tipo compatible cuando se le solicite. Un cambio estructural compartido con otra vista puede bloquearse. |
| Diagrama → inventario | Vincula una línea a una relación existente o crea una relación permitida entre fichas vinculadas. Compruebe la dirección en el inventario y los atributos requeridos. |

![Revisión de sincronización con propuestas separadas para diagrama e inventario](../assets/img/es/116_archimate_sync_revision.png)

**Desvincular referencia** conserva la línea en el diagrama y deja intacta la relación del inventario. **Mantener solo en el diagrama** excluye una línea no vinculada de la sincronización. Para reconsiderarla más adelante, seleccione la línea y elija **Incluir en la sincronización**.

Elija **Resumen** para comprobar cuántos cambios del diagrama, vínculos y relaciones nuevas del inventario se aplicarán. **Atrás** conserva su selección. **Cancelar** sale de la revisión antes del envío. **Confirmar** aplica toda la selección. Si otro usuario ha guardado una revisión diferente, revísela antes de volver a intentarlo.

![Confirmación del número de cambios, vínculos y relaciones nuevas](../assets/img/es/117_archimate_sync_confirmacion.png)

!!! warning "Deshacer solo cambia el dibujo"
    Deshacer restaura el diagrama anterior. Las relaciones creadas en el inventario permanecen allí. Si un envío pierde la conexión, la edición permanece bloqueada hasta conocer el resultado. Use **Reintentar** para comprobar el mismo envío.

### Permisos de fichas

El resumen de la ficha vinculada es de solo lectura. Elija **Abrir la ficha vinculada** para editarla con sus permisos habituales. Una persona que puede editar el diagrama pero solo leer una ficha puede actualizar el nombre de una forma. Crear una relación de inventario requiere un permiso independiente.

Si una ficha referenciada en el modelo deja de estar disponible, el diagrama se abre como vista filtrada de solo lectura. Se omiten los elementos ocultos y sus conexiones. Una asociación que existe solo en la base de datos, fuera del modelo, no bloquea por sí misma la edición.

![Diagrama filtrado con el contenido disponible para quien lo consulta](../assets/img/es/120_archimate_vista_filtrada.png)

## Puntos de vista {#viewpoints}

Un **punto de vista** (viewpoint) es una selección predefinida de tipos de elemento y de relación de ArchiMate para una audiencia o una preocupación concreta. Cada diagrama de ArchiMate se crea en un punto de vista, y este decide qué tipos de elemento ofrece la paleta.

- **Elegir uno.** El selector muestra el catálogo. Elija un punto de vista y, después, su plantilla **en blanco** o uno de sus **ejemplos** (un diagrama ya preparado). La plantilla es el contenido del diagrama desde el primer guardado.
- **Fichas vinculadas.** El campo **Fichas vinculadas** del selector ofrece las fichas cuyo tipo corresponde a un elemento que el punto de vista permite. Cada ficha que seleccione se dibuja como un nodo de ese elemento en la plantilla.
- **La paleta.** El editor ofrece solo los tipos de elemento que permite el punto de vista, además de la capa **Otros** (Grouping, Location y las uniones), que todos los puntos de vista conservan. Un diagrama creado antes de existir los puntos de vista no tiene ninguno y ofrece la paleta completa.

El catálogo se administra en **Admin → Metamodelo → Architecture Studio → Catálogo de vistas**. Cada fila muestra el icono, el nombre, la capa, los dominios, si es integrado o personalizado, el estado y el número de objetos permitidos. Los puntos de vista ocultos siguen en la lista, atenuados.

- **Los puntos de vista integrados** no se pueden eliminar. **Eliminar** los oculta, y el icono del ojo los restaura.
- **Los puntos de vista personalizados** se pueden eliminar, salvo que un diagrama los use: en ese caso el servidor lo rechaza e indica cuántos diagramas lo usan.
- **Los dominios** (negocio, aplicación, tecnología) deciden en cuál de las tres pestañas de ArchiMate se ofrece un punto de vista. Un punto de vista puede aparecer en más de una. La **capa** es una única clasificación que se muestra en el catálogo.
- **Los objetos permitidos** son los objetos empresariales que dibuja el punto de vista (consulte [Objetos empresariales](#enterprise-objects)).
- **Los ejemplos** se suben como archivo `.archimate` de Archi o como XML de ArchiMate Exchange. Cada archivo se valida primero: un archivo con problemas se rechaza y el diálogo enumera los problemas.

![El catálogo de puntos de vista de ArchiMate](../assets/img/es/110_admin_archimate_puntos_de_vista.png)

El [servidor MCP](../admin/mcp.md) expone el mismo catálogo a los asistentes mediante `list_viewpoints`.

## Objetos empresariales {#enterprise-objects}

Un **objeto empresarial** (Enterprise Object) es un tipo de elemento que el editor puede dibujar. El registro contiene dos clases:

- Los objetos **estándar** son los tipos de elemento del formato de intercambio de The Open Group. Sus nombres son fijos y puede ocultarlos. **Grouping** está bloqueado: no se puede editar y no tiene asignaciones a fichas.
- Los objetos **personalizados** los añade un administrador con **Nuevo objeto de arquitectura**. Cada uno necesita una clave que no sea un nombre de elemento de ArchiMate, un nombre y, opcionalmente, una descripción, un icono, un color, una capa y un aspecto (pasivo, de comportamiento o activo). Un objeto personalizado se dibuja como una caja genérica con su nombre.

Los objetos empresariales no se pueden eliminar: ocúltelos. Un objeto oculto sale de la paleta de dibujo y permanece en la lista de administración.

Las **asignaciones de fichas** vinculan tipos de ficha con objetos. En **Admin → Metamodelo → Architecture Studio → Mapeo de fichas**, abra una fila con **Editar asignaciones de fichas**, añada un **Tipo de ficha** y, si lo desea, uno de sus subtipos (**Todos los subtipos** si no elige ninguno), y quite una asignación con su botón de eliminar. El selector de vínculos del editor solo ofrece las fichas cuyo tipo corresponde al elemento. Un objeto bloqueado no tiene control de asignación.

Para la [Layered Dependency View](reports.md#layered-dependency-view-vista-de-dependencias-por-capas), abra **Editar asignaciones de fichas**, elija **Forma predeterminada** junto al tipo o subtipo de ficha, seleccione un objeto y pulse **Guardar valor predeterminado**. Si solo hay un objeto válido, se usa automáticamente. Si coinciden varios objetos, elegir uno predeterminado mantiene disponibles las demás asignaciones. Si coinciden varios objetos y guarda **Sin valor predeterminado**, la ficha permanece en notación estándar hasta que un administrador elija una forma. Una asignación exacta del subtipo prevalece sobre la de todos los subtipos, incluso si sus objetos están ocultos.

!!! note "Objetos personalizados en un archivo Exchange"
    Un objeto empresarial personalizado se guarda en el archivo Exchange como una **Nota** (una etiqueta), así que vuelve como una nota simple con su nombre. Su tipo, su icono y su color no se conservan. Consulte [Límites conocidos](#known-limits).

## La asignación {#mapping}

La **asignación** (mapping) indica a qué concepto de ArchiMate corresponde un tipo de ficha, un subtipo o un tipo de relación de Turbo EA. El editor la lee para decidir qué fichas pueden vincularse a qué elemento. Los tipos de ficha y los subtipos llegan a un elemento mediante las asignaciones de sus [objetos empresariales](#enterprise-objects). Cada tipo de relación lleva una relación de ArchiMate; una relación lleva además un **indicador de dirección** (si está activado, la relación de ArchiMate se dibuja desde la ficha de destino hacia la de origen; por ejemplo, «Organización *usa* Aplicación» es una relación *Serving* de ArchiMate de la aplicación a la organización) y, en Access, un **tipo de acceso**.

!!! note
    La tabla muestra las formas preferidas en las instalaciones nuevas. Las actualizaciones conservan las asignaciones y preferencias existentes. En **Admin → Metamodelo**, **Tipos de ficha** y **Architecture Studio → Mapeo de fichas** comparten la misma forma preferida para todos los subtipos o para uno concreto. Consulte [Asignación de ArchiMate](../admin/metamodel.md#archimate-mapping) para ver un ejemplo y [Color del tipo](../admin/metamodel.md#type-color) para la vista previa de la paleta. Las asignaciones de tipos de relación se editan en **Admin → Metamodelo → Relaciones**, en el diálogo de edición del tipo de relación (consulte [Asignación de ArchiMate](../admin/metamodel.md#archimate-mapping)). Use **Sincronizar** para revisar una relación dibujada antes de vincularla al inventario o crear una relación.

Los nombres de elementos y relaciones son los del formato de intercambio de The Open Group. Un subtipo sin asignación propia hereda la forma de su tipo de ficha. Las alternativas originales siguen disponibles para vincular fichas, entre ellas `Assessment` para Hito de valor, `Grouping` para Plataforma y `BusinessActor` para Organización. Una ficha de un subtipo puede vincularse a los elementos asignados a su subtipo y a los asignados a su tipo de ficha.

### Tipos de ficha y subtipos

| Tipo de ficha | Elemento ArchiMate |
|---|---|
| Objetivo | `Goal` |
| Objetivo › Objetivo de negocio | `Goal` |
| Objetivo › Hito de valor | `Value` |
| Plataforma | `TechnologyService` |
| Plataforma › Digital | `ApplicationCollaboration` |
| Plataforma › Técnica | `TechnologyService` |
| Iniciativa | `WorkPackage` |
| Organización | `Stakeholder` |
| Organización › Unidad de negocio | `BusinessActor` |
| Organización › Cliente | `BusinessActor` |
| Organización › Entidad legal | `BusinessActor` |
| Organización › Región | `Location` |
| Capacidad de negocio | `Capability` |
| Contexto de negocio | `BusinessService` |
| Contexto de negocio › Proceso | `BusinessProcess` |
| Contexto de negocio › Cadena de valor | `ValueStream` |
| Contexto de negocio › Recorrido del cliente | `BusinessProcess` |
| Contexto de negocio › Producto de negocio | `Product` |
| Contexto de negocio › Capacidad ESG | `Capability` |
| Proceso de negocio | `BusinessProcess` |
| Proceso de negocio › Categoría de proceso | `BusinessFunction` |
| Proceso de negocio › Grupo de procesos | `BusinessFunction` |
| Aplicación | `ApplicationComponent` |
| Interfaz | `ApplicationInterface` |
| Objeto de datos | `BusinessObject` |
| Componente TI | `Node` |
| Componente TI › Software | `SystemSoftware` |
| Componente TI › Hardware | `Device` |
| Componente TI › SaaS | `TechnologyService` |
| Componente TI › PaaS | `TechnologyService` |
| Componente TI › IaaS | `TechnologyService` |
| Componente TI › Servicio | `TechnologyService` |
| Componente TI › Modelo de IA | `SystemSoftware` |
| Categoría tecnológica | `Grouping` |
| Proveedor | `BusinessActor` |

### Tipos de relación

En una relación Access, `crud` significa que el tipo de acceso sigue los indicadores Create/Read/Update/Delete de la propia relación: solo lectura da Read, cualquier creación, actualización o eliminación da Write, ambas dan Read/Write y ninguna da Access simple. Las relaciones «sucede a» existen para cada tipo de ficha que las tiene y se asignan a Association, salvo la de Business Context, que tiene su propia fila en la tabla.

| Relación | Relación ArchiMate | Nota |
|---|---|---|
| Objetivo → Capacidad de negocio, *mejora* | `Association` | — |
| Plataforma → Objetivo, *apoya* | `Influence` | — |
| Plataforma → Aplicación, *ejecuta* | `Aggregation` | — |
| Plataforma → Componente TI, *implementa* | `Aggregation` | — |
| Iniciativa → Objetivo, *apoya* | `Influence` | — |
| Iniciativa → Plataforma, *afecta* | `Association` | — |
| Iniciativa → Capacidad de negocio, *mejora* | `Association` | — |
| Iniciativa → Aplicación, *afecta* | `Association` | — |
| Iniciativa → Interfaz, *afecta* | `Association` | — |
| Iniciativa → Objeto de datos, *afecta* | `Association` | — |
| Iniciativa → Componente TI, *afecta* | `Association` | — |
| Organización → Objetivo, *posee* | `Association` | — |
| Organización → Iniciativa, *posee* | `Assignment` | — |
| Organización → Contexto de negocio, *posee* | `Association` | — |
| Organización → Aplicación, *utiliza* | `Serving` | dibujada del destino al origen |
| Organización → Componente TI, *posee* | `Association` | — |
| Aplicación → Capacidad de negocio, *apoya* | `Realization` | — |
| Aplicación → Contexto de negocio, *apoya* | `Association` | — |
| Aplicación → Interfaz, *provee / consume* | `Association` | — |
| Aplicación → Objeto de datos, *CRUD* | `Access` | tipo de acceso según los indicadores CRUD |
| Aplicación → Componente TI, *utiliza* | `Serving` | dibujada del destino al origen |
| Componente TI → Categoría tecnológica, *pertenece a* | `Aggregation` | dibujada del destino al origen |
| Componente TI → Plataforma, *implementa* | `Aggregation` | dibujada del destino al origen |
| Interfaz → Objeto de datos, *transfiere* | `Association` | — |
| Interfaz → Componente TI, *utiliza* | `Association` | — |
| Proveedor → Iniciativa, *apoya* | `Association` | — |
| Proveedor → Aplicación, *ofrece* | `Association` | — |
| Proveedor → Componente TI, *ofrece* | `Association` | — |
| Contexto de negocio → Capacidad de negocio, *está asociado con* | `Association` | — |
| Proceso de negocio → Capacidad de negocio, *apoya* | `Realization` | — |
| Proceso de negocio → Aplicación, *es apoyado por* | `Serving` | dibujada del destino al origen |
| Proceso de negocio → Objeto de datos, *utiliza* | `Access` | tipo de acceso según los indicadores CRUD |
| Proceso de negocio → Componente TI, *utiliza* | `Serving` | dibujada del destino al origen |
| Proceso de negocio → Proceso de negocio, *depende de* | `Association` | — |
| Proceso de negocio → Proceso de negocio, *invoca* | `Triggering` | — |
| Proceso de negocio → Organización, *pertenece a* | `Assignment` | dibujada del destino al origen |
| Proceso de negocio → Iniciativa, *es afectado por* | `Association` | — |
| Proceso de negocio → Objetivo, *apoya* | `Influence` | — |
| Proceso de negocio → Contexto de negocio, *realiza* | `Realization` | — |
| Objetivo → Contexto de negocio, *es objetivo de* | `Association` | — |
| Objeto de datos → Objeto de datos, *se relaciona con* | `Association` | — |
| Contexto de negocio → Contexto de negocio, *sucede a* | `Triggering` | dibujada del destino al origen |

Haz clic con el botón derecho en un conector y elige **Recto** u **Ortogonal**. El conector mantiene su trazado al mover un nodo y al guardar y volver a abrir el diagrama.

## El archivo Exchange {#exchange-file}

La barra de herramientas ofrece **Exportar como archivo Exchange** e **Importar un archivo Exchange**, además de **Exportar como SVG** para obtener una imagen.

- **Exportar** descarga el diagrama como ArchiMate Model Exchange File (`.xml`, formato 3.1).
- **Importar** reemplaza todo el contenido del diagrama abierto, tras una confirmación (**¿Reemplazar el diagrama?**). Los diagramas creados con otras herramientas (como Archi) pueden leerse si siguen el formato de The Open Group.
- El XML nativo de ArchiMate Exchange admite hasta **10 MiB** (10.485.760 bytes UTF-8) entre todas las vistas del archivo. Este límite se aplica a la importación, validación, vista previa y aplicación de la sincronización. Se rechazan archivos con declaraciones DOCTYPE o de entidades.
- Los [diagramas DrawIO](diagrams.md) usan otro formato incluso con la notación ArchiMate.

**Lo que no se conserva al importar:**

- **Carpetas** (la sección `organizations`): se descartan y el editor se lo indica.
- **Notas, grupos y conexiones simples** de otras herramientas: se ignoran las etiquetas y los contenedores sin un elemento detrás, así como las conexiones sin una relación.
- **Tipos de propiedad distintos de string**: cada definición de propiedad se lee como cadena de texto.
- **Otros idiomas de un nombre**: solo se conserva un nombre por elemento, relación y vista.
- Otras herramientas pueden ignorar los ajustes de texto por aparición, los nombres locales y las posiciones de etiquetas de relación de Turbo EA. Turbo EA los conserva en sus propios archivos Exchange.

## Comprobar el modelo

El botón **Comprobar el modelo** de la barra de herramientas envía el diagrama actual al servidor, que lo valida con las reglas de intercambio de The Open Group y enumera cada problema que encuentra (como máximo 100). Cada mensaje tiene un código; el símbolo `…` representa el nombre o el identificador afectado:

| Code | Mensaje |
|---|---|
| `too_large` | El modelo XML en UTF-8 supera los 10 MiB. |
| `xml_invalid` | El modelo no es un XML bien formado. |
| `dtd_forbidden` | No se permiten las declaraciones DOCTYPE ni de entidad. |
| `wrong_root` | El elemento raíz no es un modelo ArchiMate. |
| `missing_identifier` | Un elemento, una relación o un nodo del diagrama no tiene identificador. |
| `unknown_element_type` | Tipo de elemento desconocido: … |
| `unknown_relationship_type` | Tipo de relación desconocido: … |
| `unknown_access_type` | Tipo de acceso desconocido en … |
| `duplicate_identifier` | Identificador duplicado: … |
| `dangling_source` | La relación … parte de algo que no existe. |
| `dangling_target` | La relación … termina en algo que no existe. |
| `relationship_not_allowed` | ArchiMate no permite la relación …: ni entre estos dos elementos, ni de una relación hacia sí misma. |
| `dangling_element_ref` | El nodo del diagrama … muestra un elemento que no existe. |
| `dangling_relationship_ref` | La conexión del diagrama … muestra una relación que no existe. |
| `connection_endpoint_mismatch` | La conexión del diagrama … no une los nodos de su relación. |

La comprobación de relaciones también rechaza una relación que apunta a otra relación, salvo que sea una Association, Aggregation o Composition. Si no hay nada que informar, el cuadro de diálogo dice **No se encontraron problemas.**

## Atajos de teclado

Pulse **Atajos de teclado** en la barra de herramientas para ver la lista. Haga clic primero en el lienzo para que tenga el foco.

| Acción | Atajo |
|--------|-------|
| Deshacer | `Ctrl+Z` |
| Rehacer | `Ctrl+Y` / `Ctrl+Shift+Z` |
| Copiar | `Ctrl+C` |
| Pegar | `Ctrl+V` |
| Eliminar | `Delete` / `Backspace` |
| Renombrar | `F2` / `Enter` |
| Seleccionar todo | `Ctrl+A` |
| Acercar | `Ctrl++` |
| Alejar | `Ctrl+-` |
| Ajustar a la pantalla | `Ctrl+0` |

En la paleta, `Enter` o `Space` sobre una entrada enfocada suelta ese elemento.

## Límites conocidos {#known-limits}

- **Se edita una sola vista por archivo.** Si un archivo importado contiene varias vistas, se edita la primera y las demás se conservan intactas al guardar.
- **Las relaciones entre relaciones** (una Association, Aggregation o Composition que apunta a otra relación) se leen y se escriben, y el comprobador las acepta, pero no se dibujan.
- **Dibujar una relación requiere el ratón.** El teclado puede soltar elementos, pero no conectarlos.
- **Las colocaciones con teclado se apilan.** Cada elemento soltado con `Enter` o `Space` cae en el centro del área visible, así que las colocaciones sucesivas se superponen hasta que las mueva.
- **Todavía no se pueden publicar.** Los diagramas ArchiMate no se pueden publicar ni incrustar; puede abrirlos desde **Diagramas**, Architecture Studio o una ficha vinculada.
- **Los conectores (junctions) no tienen etiqueta.** Un conector And u Or es un simple punto.
- Los administradores editan las [asignaciones de tipos de relación](#mapping) en el metamodelo. Las carpetas se descartan al importar (consulte [El archivo Exchange](#exchange-file)) y un objeto empresarial personalizado se guarda como nota simple (consulte [Objetos empresariales](#enterprise-objects)).

---

ArchiMate® es una marca registrada de The Open Group. Turbo EA dibuja la notación ArchiMate y no está certificado por The Open Group.
