# Hidden Gems: Scouting Interactivo, Análisis de Mercado y Recomendador de Plantilla

**Hidden Gems** es un proyecto de análisis de datos y machine learning para la dirección deportiva y el scouting en el fútbol. Tiene dos partes:

1. **EDA**: un análisis exploratorio que cruza el rendimiento (FBref) con el valor de mercado (Transfermarkt) para demostrar que hay talento de alto rendimiento a bajo coste.
2. **Recomendador de plantilla (machine learning)**: cinco modelos entrenados con trece temporadas de Transfermarkt que, para un club y un presupuesto, dicen **a quién fichar, cuánto le costaría a ese club y si saldrá bien**.

Todo se usa desde una **app en Streamlit**.

> *"El mercado dicta el precio, pero los datos revelan el valor: el talento asequible existe para quienes saben **dónde, cómo y para qué buscar**."*

## La app

La app tiene cinco secciones. Las cuatro primeras son el EDA y la quinta es el recomendador.

1. **Solidez y eficiencia defensiva:** defensas y mediocentros de equipos de tabla media o baja cuyo rendimiento (intercepciones, limpieza en el corte) supera al de jugadores de equipos de Champions.
2. **Análisis de sobreprecio:** coste por demarcación y cuartil de mercado, y la diferencia entre lo que se paga por posiciones ofensivas y defensivas.
3. **Producción ofensiva frente a mercado:** promesas sub-23 de menos de 5 M€ y su producción (goles y asistencias por 90 minutos ajustados por liga), comparada con los umbrales de los cuartiles de élite.
4. **AI Scout Pro (clones estadísticos):** similitud del coseno sobre métricas por 90 minutos estandarizadas para encontrar los jugadores que más se parecen a uno dado.
5. **Recomendador de plantilla (machine learning):** se elige liga, club, presupuesto, edad máxima y realismo mínimo, y tiene cinco pestañas:
   - **Plan de plantilla:** diagnóstico de las posiciones más flojas del equipo y la mejor combinación de fichajes que cabe en el presupuesto.
   - **Buscar por posición:** los mejores candidatos para un puesto, ordenados por rendimiento (50 %), mercado (20 %) y encaje en el club (30 %).
   - **Perfiles espejo:** jugadores que juegan como uno dado, con su precio y su encaje para el club.
   - **Gangas fuera del top 5:** jugadores de otras ligas con opciones de revalorizarse.
   - **Cómo funciona:** los modelos y sus resultados en el backtest.

Cada candidato trae su **precio estimado para ese club**, su **probabilidad de ser titular allí**, lo **realista** que es el fichaje para un club así y su **probabilidad de revalorizarse**, con los motivos.

## Los modelos

| Modelo | Pregunta | Técnica | Resultado | Referencia sin modelo |
|---|---|---|---|---|
| **A · Valor justo** | ¿Cuánto debería valer por su rendimiento? | LightGBM | Error típico del 25 % (validación por jugador) | 61 % (mediana por liga, posición y edad) |
| **B · Revalorización** | ¿Subirá su valor un 50 % y 1 M€ o más en un año? | LightGBM + HistGradientBoosting, 77 variables | AUC 0,83 en el examen · 1 de cada 2 de su top 50 da el salto (52 % de media en 5 temporadas, IC 95 %: 45–58 %) | 1 de cada 9 al azar |
| **C · Éxito del fichaje** | ¿Jugará la mitad de los minutos de liga en su nuevo club? | LightGBM pequeño y regularizado | Su 20 % más seguro acierta el 70 % en el examen | 45 % de media |
| **D · Precio real** | ¿Cuánto le costaría a este club? | LightGBM con pérdida Huber | Error típico del 33 % en el examen | 44 % (valor de Transfermarkt tal cual) |
| **E · Realismo** | ¿Es un fichaje típico para un club así? | LightGBM LambdaRank | El fichaje real está en su top 50 el 58 % de las veces en el examen | 6 % al azar |

**Cómo se validan:** con un **backtest temporal**. Cada modelo se entrena solo con temporadas anteriores a la que se prueba, y la última temporada (24/25 en el modelo B y el verano de 2025 en C, D y E) se dejó aparte como **examen final**: no se miró hasta tener los modelos cerrados. El modelo A, que tasa el valor actual, se valida con `GroupKFold` por jugador. Las explicaciones de cada jugador salen de **SHAP**.

**Cómo llega a la app:** el notebook 04 deja calculado el encaje de cada jugador para cada uno de los 96 clubes del top 5 (`encaje_clubes_2025.csv.gz`, 321.312 filas). La app no ejecuta ningún modelo: solo consulta esa tabla, así que responde al momento y no depende de la versión de Python.

## Fuentes de datos

| Fuente | Qué aporta | Cobertura |
|---|---|---|
| **Transfermarkt**, a través del dataset de Kaggle [Football Data from Transfermarkt](https://www.kaggle.com/datasets/davidcariboo/player-scores) (generado por [dcaribou/transfermarkt-datasets](https://github.com/dcaribou/transfermarkt-datasets) y actualizado cada semana) | Valores de mercado, partidos, alineaciones, minutos, eventos de partido, traspasos con precio, clubes y competiciones | 14 ligas europeas · temporadas 2013/14 a 2025/26 · última valoración: 12/06/2026 |
| **FBref** | Estadísticas por jugador de la temporada 2025/26: tiros, centros, entradas, intercepciones, faltas, goles, asistencias… | Las 5 grandes ligas |

Con esto se construyen **84.032 temporadas de jugador**, **6.117 fichajes de verano** y **9.156 traspasos con precio**. Las dos fuentes se cruzan por nombre, año de nacimiento y minutos de liga, y quedan **1.468 jugadores** de campo del top 5 con 900 minutos o más y con datos de las dos.

## Estructura del proyecto

```
HiddenGemsEDA/
│
├── dataset_transfermarkt/                  # CSVs originales (se descargan de Drive, no están en el repo)
├── data/
│   └── procesado/                          # Lo que generan los notebooks 02-04 y usa la app
│
├── EDA/
│   ├── EDAHipotesis_1.ipynb                # Eficiencia defensiva y riesgo
│   ├── EDAHipotesis_2.ipynb                # Sobreprecio por demarcación
│   └── EDAHipotesis_3.ipynb                # Producción ofensiva y AI Scout Pro
│
├── 02_modelos_historico_transfermarkt.ipynb  # Tabla jugador-temporada, nivel de cada liga y modelos A y B
├── 03_fichajes.ipynb                       # Fichajes históricos y modelos C, D y E
├── 04_recomendador.ipynb                   # Cruce con FBref, estilo, recomendador y tabla de encaje
├── 05_guia_presentacion.ipynb              # Guion de la presentación
│
├── app.py                                  # App de Streamlit
├── recomendador.py                         # Motor del recomendador que usa la app
├── Hidden Gems · Memoria del proyecto de machine learning.pdf
├── requirements.txt
├── README.md
└── .gitignore
```

## Instalación y uso

### 1. Descargar los datos

**Primer paso:** descarga la carpeta de Drive y descomprímela con el nombre que tiene (`dataset_transfermarkt/`) en la raíz del proyecto.

https://drive.google.com/drive/folders/1-0UaUF31vl0jIp71guBra3jBsIhe210N?usp=drive_link

### 2. Clonar el repositorio

```
git clone https://github.com/9ndeer/hiddengemseda.git
cd hiddengemseda
```

### 3. Instalar las dependencias

Con Python 3.11:

```
pip install -r requirements.txt
```

### 4. Lanzar la app

```
streamlit run app.py
```

Se abrirá una pestaña en el navegador con la app. Si no encuentra los CSVs de las secciones del EDA, los descarga sola de Drive. El recomendador usa lo que ya está en `data/procesado/`, así que funciona sin ejecutar ningún notebook.

### 5. Volver a entrenar los modelos (opcional)

Para regenerar todo con datos nuevos, ejecuta los notebooks **en este orden**: `02` → `03` → `04`. Cada uno guarda en `data/procesado/` lo que necesita el siguiente, y el 04 deja la tabla de encaje que consulta la app. Los notebooks necesitan además:

```
pip install seaborn rapidfuzz ftfy cloudpickle jupyter
```

Ejecuta el 03 y el 04 con la misma versión de Python: el 04 carga la función que guarda el 03.

## Tecnologías

* **Lenguaje:** Python 3
* **App:** [Streamlit](https://streamlit.io/)
* **Datos:** Pandas, NumPy y [DuckDB](https://duckdb.org/) (SQL en memoria)
* **Machine learning:** LightGBM (clasificación, regresión con pérdida Huber y LambdaRank), scikit-learn (HistGradientBoosting, KMeans, validación), SHAP
* **Similitud y cruce de fuentes:** similitud del coseno con pesos por fiabilidad, RapidFuzz
* **Visualización:** Plotly, Matplotlib y Seaborn
* **Descarga de datos:** gdown

## Limitaciones

* **Sin juego con balón:** el fichero de FBref de esta temporada ya no trae pases, progresión ni presión, así que un mediocentro organizador o un central con buena salida no se distinguen.
* **El valor de mercado es una estimación de Transfermarkt**, no un precio. Por eso el precio real se aprende de los traspasos pagados (modelo D).
* **Lo que no está en los datos:** lesiones, el entrenador, el vestuario o la política de cantera de un club (por ejemplo, el Athletic) no los ve ningún modelo.
* **Solo las 5 grandes ligas tienen estilo:** fuera del top 5 no hay datos de FBref y solo se usan los modelos de Transfermarkt.

## Documentación

* **Memoria del proyecto:** `Hidden Gems · Memoria del proyecto de machine learning.pdf`, con los datos, la metodología, los modelos, la app y las limitaciones.
* **Guía de la presentación:** `05_guia_presentacion.ipynb`.
