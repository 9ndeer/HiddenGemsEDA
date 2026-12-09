"""Motor del recomendador de plantilla (apartado "Recomendador" de app.py).

Son las mismas funciones del notebook 04 (similares, buscar, diagnostico, plan_plantilla, gangas_fuera_top5),
pero sin Streamlit ni gráficas: la app solo pinta lo que devuelven.

No entrena nada. Lee lo que dejan guardado los notebooks en data/procesado/:
    universo_recomendador_2025.csv   jugadores del top 5 con su estilo, arquetipo, rendimiento y mercado (nb 04)
    fiabilidad_metricas.csv          peso de cada métrica de estilo por posición (nb 04)
    jugadores_actual_2025.csv        temporada actual de todos los jugadores de las 14 ligas (nb 04)
    plantillas_top5_2025.csv         todos los jugadores de cada club del top 5, para el diagnóstico (nb 04)
    scores_tm_2025.csv               valor justo, probabilidad de salto y motivos (nb 02)
    clubes_tm.csv                    nombres de los clubes (nb 03)
    evaluar_fichajes.pkl             precio, éxito y afinidad para un club: función + tablas + modelos (nb 03)
    modelo_salto.joblib              modelo B, solo para explicar con SHAP a quien no traiga motivos (nb 02)
"""
import itertools
from pathlib import Path

import cloudpickle
import joblib
import numpy as np
import pandas as pd

TEMPORADA = 2025
MIN_MINUTOS = 900
LIGAS_TOP5 = {'GB1': 'Premier League', 'ES1': 'LaLiga', 'IT1': 'Serie A', 'L1': 'Bundesliga', 'FR1': 'Ligue 1'}
LIGAS = {**LIGAS_TOP5, 'PO1': 'Liga Portugal', 'NL1': 'Eredivisie', 'BE1': 'Pro League (Bélgica)',
         'TR1': 'Süper Lig (Turquía)', 'SC1': 'Premiership (Escocia)', 'GR1': 'Super League (Grecia)',
         'DK1': 'Superliga (Dinamarca)', 'RU1': 'Premier Liga (Rusia)', 'UKR1': 'Premier Liha (Ucrania)'}
GRUPOS = ['Central', 'Lateral', 'Mediocentro', 'Mediapunta/Extremo', 'Delantero']
FORMACION = {'Central': 2, 'Lateral': 2, 'Mediocentro': 2, 'Mediapunta/Extremo': 3, 'Delantero': 1}   # 4-2-3-1

ETIQUETAS = {'goles_np_p90': 'Goles (sin pen.)', 'asis_p90': 'Asistencias', 'tiros_p90': 'Tiros',
             'precision_tiro': 'Precisión tiro', 'centros_p90': 'Centros', 'entradas_p90': 'Entradas',
             'intercep_p90': 'Intercepciones', 'faltas_p90': 'Faltas cometidas', 'faltas_recib_p90': 'Faltas recibidas',
             'fueras_juego_p90': 'Fueras de juego', 'goles_cabeza_p90': 'Goles de cabeza', 'altura': 'Altura',
             'amarillas_p90': 'Amarillas', 'impacto_p90': 'Impacto +/-90', 'on_off': 'On-Off',
             'pct_titular': '% titularidades'}

# Pesos del rendimiento por posición (opinión de entrenador, igual que en el notebook 04)
PESOS_POR_GRUPO = {
    'Central': {'intercep_p90': 1.5, 'entradas_p90': 1, 'impacto_p90': 1, 'altura': .5, 'goles_cabeza_p90': .3,
                'faltas_p90': -.5, 'amarillas_p90': -.5},
    'Lateral': {'centros_p90': 1, 'asis_p90': 1, 'entradas_p90': 1, 'intercep_p90': .5, 'impacto_p90': .7},
    'Mediocentro': {'entradas_p90': 1, 'intercep_p90': 1, 'asis_p90': .7, 'impacto_p90': 1, 'faltas_p90': -.3},
    'Mediapunta/Extremo': {'goles_np_p90': 1, 'asis_p90': 1, 'faltas_recib_p90': .5, 'centros_p90': .5,
                           'tiros_p90': .5, 'impacto_p90': .5},
    'Delantero': {'goles_np_p90': 1.5, 'precision_tiro': .5, 'tiros_p90': .5, 'asis_p90': .5,
                  'goles_cabeza_p90': .3, 'impacto_p90': .5},
}

# Para escribir los motivos de SHAP (igual que en los notebooks 02 y 04)
PORCENTAJES = {'cuota_minutos', 'cuota_minutos_prev', 'pct_titular', 'pct_titular_prev', 'capitania', 'pct_sin_jugar',
               'pct_sustituido', 'cuota_primer_tercio', 'cuota_ultimo_tercio', 'cuota_ult10', 'peso_goles_club',
               'peso_ga_club', 'rango_valor_club'}
CAMBIOS = {'crec_valor', 'caida_desde_max', 'crec_valor_2a', 'crec_intra', 'ultimo_cambio', 'valor_vs_pares',
           'valor_vs_club', 'res_valor_justo', 'fee_vs_valor', 'inflacion_liga'}

ARCHIVOS = {
    'universo': f'universo_recomendador_{TEMPORADA}.csv',
    'fiabilidad': 'fiabilidad_metricas.csv',
    'jugadores': f'jugadores_actual_{TEMPORADA}.csv',
    'plantillas': f'plantillas_top5_{TEMPORADA}.csv',
    'scores': f'scores_tm_{TEMPORADA}.csv',
    'clubes': 'clubes_tm.csv',
    'evaluar': 'evaluar_fichajes.pkl',
    'salto': 'modelo_salto.joblib',
}
OPCIONALES = {'salto'}      # sin él, la app funciona igual pero no explica a los que no traen motivos
GENERADO_POR = {'universo': '04', 'fiabilidad': '04', 'jugadores': '04', 'plantillas': '04', 'scores': '02',
                'clubes': '03', 'evaluar': '03', 'salto': '02'}


def archivos_que_faltan(carpeta):
    # {archivo que falta: notebook que lo genera}
    carpeta = Path(carpeta)
    return {n: GENERADO_POR[k] for k, n in ARCHIVOS.items() if k not in OPCIONALES and not (carpeta / n).exists()}


class Recomendador:
    def __init__(self, carpeta='data/procesado'):
        d = Path(carpeta)
        self.universo = pd.read_csv(d / ARCHIVOS['universo'])
        self.universo['motivos'] = self.universo['motivos'].fillna('')
        self.fiab = pd.read_csv(d / ARCHIVOS['fiabilidad'], index_col=0)
        self.origen = pd.read_csv(d / ARCHIVOS['jugadores']).drop_duplicates('player_id').set_index('player_id')
        self.plantillas = pd.read_csv(d / ARCHIVOS['plantillas'])
        self.scores = pd.read_csv(d / ARCHIVOS['scores'])
        self.scores['motivos'] = self.scores['motivos'].fillna('')
        clubes = pd.read_csv(d / ARCHIVOS['clubes'])
        self.clubes = clubes[clubes['season'] == TEMPORADA].drop_duplicates('club_id').set_index('club_id')
        with open(d / ARCHIVOS['evaluar'], 'rb') as fh:
            self._evaluar_fichajes = cloudpickle.load(fh)
        ruta_salto = d / ARCHIVOS['salto']
        self.m_salto = joblib.load(ruta_salto) if ruta_salto.exists() else None
        self._referencias = {}

        # Estilo: las métricas son las columnas de la tabla de fiabilidad (las mismas que en el notebook 04)
        self.estilo = [c for c in self.fiab.columns if c in self.universo.columns]
        extra = ['amarillas_p90', 'impacto_p90', 'on_off', 'pct_titular']
        self.metricas = [c for c in self.estilo + extra if f'pct_{c}' in self.universo.columns]
        u = self.universo
        self._media_g = u.groupby('grupo')[self.estilo].mean()
        self._desv_g = u.groupby('grupo')[self.estilo].std(ddof=0).replace(0, 1)
        self.z_grupo = self._estilo_ponderado(u)
        self.z_global = ((u[self.estilo] - u[self.estilo].mean()) / u[self.estilo].std(ddof=0)
                         * np.sqrt(self.fiab.mean()[self.estilo].to_numpy()))

    # ------------------------------------------------------------------ utilidades
    def _estilo_ponderado(self, d):
        # Estandarizado dentro de su posición y multiplicado por la raíz de la fiabilidad:
        # el coseno sobre estas columnas es un coseno ponderado por fiabilidad
        z = (d[self.estilo] - self._media_g.loc[d['grupo']].to_numpy()) / self._desv_g.loc[d['grupo']].to_numpy()
        return z * np.sqrt(self.fiab.loc[d['grupo'], self.estilo].to_numpy())

    def clubes_top5(self):
        # Clubes del top 5 con su nombre corto de FBref ('Getafe' en vez de 'Getafe CF') y su liga
        p = self.plantillas[~self.plantillas['Squad'].str.contains(',', na=True)]
        corto = p.groupby('club_id')['Squad'].agg(lambda x: x.mode().iloc[0])
        c = self.universo.groupby('club_id').agg(liga=('liga', 'first')).reset_index()
        c['club'] = c['club_id'].map(corto).fillna(c['club_id'].map(self.clubes['club']))
        c['liga_nombre'] = c['liga'].map(LIGAS_TOP5)
        return c.sort_values(['liga_nombre', 'club'])[['club_id', 'club', 'liga', 'liga_nombre']].reset_index(drop=True)

    def nombre_club(self, club_id):
        return self.clubes['club'].get(club_id, str(club_id))

    def jugadores(self):
        # Para el buscador de la app: una fila por jugador del universo
        u = self.universo
        return u.assign(etiqueta=u['Player'] + ' · ' + u['Squad'] + ' (' + u['posicion'].fillna('') + ')')[
            ['player_id', 'etiqueta', 'Player', 'Squad', 'club_id', 'grupo', 'Min']].sort_values('Min', ascending=False)

    # ------------------------------------------------------------------ encaje en un club (notebook 03)
    def evaluar_para_club(self, ids, club_id):
        # Precio estimado (modelo D), probabilidad de ser titular (C) y realismo (percentil de la afinidad, E)
        o = self._evaluar_fichajes(list(ids), club_id)
        o['grupo'] = self.origen.loc[o.index, 'grupo']
        o['realismo'] = np.nan
        for grupo, sub in o.groupby('grupo'):
            if (club_id, grupo) not in self._referencias:   # todos los de esa posición en las 14 ligas, como referencia
                ref = self.origen.index[(self.origen['minutos'] >= 450) & (self.origen['grupo'] == grupo)
                                        & (self.origen['club_id'] != club_id)]
                self._referencias[(club_id, grupo)] = np.sort(
                    self._evaluar_fichajes(list(ref), club_id)['afinidad'].to_numpy())
            ref = self._referencias[(club_id, grupo)]
            o.loc[sub.index, 'realismo'] = np.searchsorted(ref, sub['afinidad'].to_numpy()) / len(ref)
        o['precio_est_M'] = o['precio_est'] / 1e6
        return o[['precio_est_M', 'prob_exito', 'realismo']]

    def _con_encaje(self, t, club_id):
        return t.join(self.evaluar_para_club(t['player_id'].tolist(), club_id), on='player_id')

    # ------------------------------------------------------------------ motivos (SHAP del modelo B, notebook 02)
    def _formatear_valor(self, col, v):
        if pd.isna(v):
            return 's/d'
        if col.endswith('_cod'):
            return str(self.m_salto['categorias'][col[:-4]].get(int(v), '?'))
        if col in PORCENTAJES:
            return f'{100 * v:.0f} %'
        if col in CAMBIOS:
            return f'{100 * (np.exp(v) - 1):+.0f} %'
        if col in ('edad', 'anios_en_club', 'anios_valorado'):
            return f'{v:.1f} años' if col != 'edad' else f'{v:.0f} años'
        if col in ('log_valor', 'log_valor_club', 'valor_mediano_liga'):
            return f'{np.exp(v) / 1e6:.1f} M€'
        if col == 'log_fee_llegada':
            return f'{np.expm1(v):.1f} M€'
        if col.startswith('min') or col in ('altura', 'n_posiciones', 'cambios_lesion', 'minuto_sale', 'tit_ult10',
                                            'rango_minutos_club', 'dias_entre_ultimas'):
            return f'{v:.0f}'
        return f'{v:.2f}'

    def explicar_salto(self, ids, n=3):
        # Las n variables que más empujan (▲) o frenan (▼) la probabilidad de salto de cada jugador
        ids = [i for i in ids if i in self.origen.index]
        if self.m_salto is None or not ids:
            return pd.Series('', index=ids, dtype=object)
        try:
            import shap
        except ImportError:
            return pd.Series('', index=ids, dtype=object)
        feats, modelos = self.m_salto['feats'], self.m_salto['modelos']
        X = self.origen.loc[ids, feats].astype(float)

        def logit(Z):
            p = np.clip(np.mean([m.predict_proba(Z)[:, 1] for m in modelos], axis=0), 1e-9, 1 - 1e-9)
            return np.log(p / (1 - p))

        sv = shap.PermutationExplainer(logit, self.m_salto['fondo'])(X, max_evals=2 * len(feats) + 1, silent=True).values
        textos = []
        for i in range(len(X)):
            orden = np.argsort(-np.abs(sv[i]))[:n]
            textos.append(' · '.join(f"{'▲' if sv[i, j] > 0 else '▼'} {self.m_salto['etiquetas'].get(feats[j], feats[j])} "
                                     f"({self._formatear_valor(feats[j], X.iat[i, j])})" for j in orden))
        return pd.Series(textos, index=X.index)

    def _rellenar_motivos(self, t):
        faltan = t.index[t['motivos'] == '']
        if len(faltan):
            t.loc[faltan, 'motivos'] = self.explicar_salto(t.loc[faltan, 'player_id'].tolist()).reindex(
                t.loc[faltan, 'player_id']).fillna('').to_numpy()
        return t

    # ------------------------------------------------------------------ 1. perfiles espejo
    def similares(self, player_id, n=10, misma_posicion=True, presupuesto_max=None, edad_max=None,
                  excluir_mismo_club=True, club_id=None, realismo_min=None):
        u = self.universo
        i = u.index[u['player_id'] == player_id][0]
        obj = u.loc[i]
        Z = self.z_grupo if misma_posicion else self.z_global
        cand = u.index[u['grupo'] == obj['grupo']] if misma_posicion else u.index
        v, M = Z.loc[i].to_numpy(), Z.loc[cand].to_numpy()
        cos = M @ v / (np.linalg.norm(M, axis=1) * np.linalg.norm(v) + 1e-9)
        res = u.loc[cand].assign(similitud=100 * cos).drop(index=i)
        if excluir_mismo_club:
            res = res[res['club_id'] != obj['club_id']]
        if club_id is not None:             # tampoco los que ya son de tu club
            res = res[res['club_id'] != club_id]
        if edad_max is not None:
            res = res[res['edad'] <= edad_max]
        res = res.sort_values('similitud', ascending=False)
        if club_id is not None:
            res = self._con_encaje(res.head(150), club_id)
        precio = 'precio_est_M' if club_id is not None else 'valor_M'
        if presupuesto_max is not None:
            res = res[res[precio] <= presupuesto_max]
        if club_id is not None and realismo_min is not None:
            res = res[res['realismo'] >= realismo_min]
        return obj, res.head(n)

    def percentiles(self, player_ids):
        # Percentil de cada jugador dentro de su posición en cada métrica (para el radar)
        u = self.universo.set_index('player_id').loc[player_ids]
        datos = u[[f'pct_{c}' for c in self.metricas]] * 100
        datos.columns = [ETIQUETAS[c[4:]] for c in datos.columns]
        return datos.set_index(u['Player'])

    # ------------------------------------------------------------------ 2. fichaje por necesidad
    def buscar(self, grupo, presupuesto_max=None, edad_max=None, edad_min=None, pie=None, altura_min=None,
               contrato_hasta=None, arquetipo=None, club_id=None, peso_mercado=.2, peso_encaje=.3,
               realismo_min=0.5, n=15):
        c = self.universo[self.universo['grupo'] == grupo].copy()
        if edad_max is not None:        c = c[c['edad'] <= edad_max]
        if edad_min is not None:        c = c[c['edad'] >= edad_min]
        if pie is not None:             c = c[c['pie'] == pie]
        if altura_min is not None:      c = c[c['altura'] >= altura_min]
        if contrato_hasta is not None:  c = c[c['fin_contrato'] <= contrato_hasta]
        if arquetipo is not None:       c = c[c['arquetipo'] == arquetipo]
        if club_id is not None:
            c = c[c['club_id'] != club_id]
            if c.empty:
                return c
            c = self._con_encaje(c, club_id)
            if presupuesto_max is not None:
                c = c[c['precio_est_M'] <= presupuesto_max]
            if realismo_min is not None:      # fuera los fichajes que un club así no hace nunca
                c = c[c['realismo'] >= realismo_min]
            c['encaje'] = (c['prob_exito'].rank(pct=True) + c['realismo']) / 2
            c['puntuacion'] = ((1 - peso_mercado - peso_encaje) * c['rendimiento'] + peso_mercado * c['mercado']
                               + peso_encaje * c['encaje'])
        else:
            if presupuesto_max is not None:
                c = c[c['valor_M'] <= presupuesto_max]
            c['puntuacion'] = (1 - peso_mercado - .1) * c['rendimiento'] + (peso_mercado + .1) * c['mercado']
        # Redondeo como en el notebook 04, para que el plan salga igual
        return c.sort_values('puntuacion', ascending=False).head(n).round(2)

    # ------------------------------------------------------------------ 3. plan de plantilla
    def diagnostico(self, club_id):
        plantilla = self.plantillas[self.plantillas['club_id'] == club_id].merge(
            self.universo[['player_id', 'rendimiento']], on='player_id', how='left')
        filas = []
        for grupo, puestos in FORMACION.items():
            g = plantilla[plantilla['grupo'] == grupo]
            fiables = g[(g['Min'] >= MIN_MINUTOS) & g['rendimiento'].notna()]
            calidad = np.average(fiables['rendimiento'], weights=fiables['Min']) if len(fiables) else 0.0
            en_riesgo = (g['edad'] >= 31) | (g['fin_contrato'] <= TEMPORADA + 2)
            riesgo = g.loc[en_riesgo, 'Min'].sum() / g['Min'].sum() if g['Min'].sum() else 1.0
            cobertura = min(len(fiables) / puestos, 1)
            filas.append({'grupo': grupo, 'jugadores': len(g), 'con +900 min': len(fiables), 'calidad': calidad,
                          'riesgo': riesgo, 'cobertura': cobertura,
                          'necesidad': .5 * (1 - calidad) + .3 * riesgo + .2 * (1 - cobertura),
                          'quién juega': ', '.join(fiables.sort_values('Min', ascending=False)['Player'].head(4))})
        return pd.DataFrame(filas).set_index('grupo').sort_values('necesidad', ascending=False)

    def plan_plantilla(self, club_id, presupuesto_M, n_necesidades=3, edad_max=None, candidatos=6,
                       peso_mercado=.2, peso_encaje=.3, realismo_min=0.5, explicar=True):
        diag = self.diagnostico(club_id)
        necesidades = diag.index[:n_necesidades].tolist()
        listas = []
        for g in necesidades:
            c = self.buscar(g, presupuesto_max=presupuesto_M, edad_max=edad_max, club_id=club_id,
                            peso_mercado=peso_mercado, peso_encaje=peso_encaje, realismo_min=realismo_min,
                            n=candidatos).reset_index(drop=True)
            listas.append(c[c['precio_est_M'].notna()] if len(c) else c)
        # La mejor combinación (un fichaje por necesidad) que cabe en el presupuesto
        mejor, mejor_valor = None, -np.inf
        for combo in itertools.product(*[range(len(l)) for l in listas]):
            coste = sum(listas[i].at[k, 'precio_est_M'] for i, k in enumerate(combo))
            if coste > presupuesto_M:
                continue
            valor = sum(listas[i].at[k, 'puntuacion'] * diag.at[necesidades[i], 'necesidad'] for i, k in enumerate(combo))
            if valor > mejor_valor:
                mejor, mejor_valor = combo, valor
        if mejor is None:
            return diag, None
        plan = pd.concat([listas[i].iloc[[k]].assign(necesidad=necesidades[i]) for i, k in enumerate(mejor)])
        plan['mejora_vs_actual'] = plan['rendimiento'] - diag.loc[plan['necesidad'], 'calidad'].to_numpy()
        if explicar:
            plan['motivos'] = self.explicar_salto(plan['player_id'].tolist()).reindex(plan['player_id']).fillna('').to_numpy()
        return diag, plan.reset_index(drop=True)

    # ------------------------------------------------------------------ 4. gangas fuera del top 5
    def gangas_fuera_top5(self, grupo=None, presupuesto_max=5, edad_max=23, club_id=None, n=15):
        s = self.scores[~self.scores['liga'].isin(LIGAS_TOP5)].copy()
        if grupo is not None:
            s = s[s['grupo'] == grupo]
        s = s[s['edad'] <= edad_max]
        partes = [s['prob_salto'].rank(pct=True), s['ratio_valor'].rank(pct=True), s['cuota_minutos'].rank(pct=True)]
        if club_id is not None:
            s = s.join(self.evaluar_para_club(s['player_id'].tolist(), club_id), on='player_id')
            s = s[s['precio_est_M'] <= presupuesto_max]
            partes = [p.loc[s.index] for p in partes] + [s['prob_exito'].rank(pct=True), s['realismo']]
        else:
            s = s[s['valor_M'] <= presupuesto_max]
            partes = [p.loc[s.index] for p in partes]
        s['puntuacion'] = sum(partes) / len(partes)
        return s.sort_values('puntuacion', ascending=False).head(n)
