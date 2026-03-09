# -*- coding: utf-8 -*-
"""
Created on Fri Feb 27 16:17:04 2026
Centro Guatemalteco de Investigación y Capacitación de la Caña de Azúcar
Área: Agricultura Inteligente
Año: 07/01/2026
@author: Ing. Danny Santos
Script para obtener datos climáticos a nivel de lote

"""

import re
from pathlib import Path
import pandas as pd
import geopandas as gpd
import rasterio
from rasterstats import zonal_stats
from tqdm import tqdm

# =========================
# CONFIGURA TUS RUTAS
# =========================
BASE_RASTERS = Path(r"C:\Users\eagriculturai\Documents\AGRICULTURA_INTELIGENTE_GENERAL\05_PRIORIDADES\2025\1_PROYECTO_ANALISIS_PRODUCTIVIDAD\2025\OUT_RASTER")   # <-- Carpeta raíz (contiene 2024, 2025, 2026...)
LOTES_PATH  = Path(r"C:\Users\eagriculturai\Documents\AGRICULTURA_INTELIGENTE_GENERAL\05_PRIORIDADES\2025\1_PROYECTO_ANALISIS_PRODUCTIVIDAD\2025\VECTORES\01-INDUSTRIA_Z25-26_20251204.shp")  # o shapefile/sde exportado
LOTES_LAYER = None  # si es GPKG con varias capas, pon el nombre; si no, déjalo None

OUT_CSV     = Path(r"C:\Users\eagriculturai\Documents\AGRICULTURA_INTELIGENTE_GENERAL\05_PRIORIDADES\2025\1_PROYECTO_ANALISIS_PRODUCTIVIDAD\2025\OUT_TABLE\clima_diario_por_lote.csv")
LOTE_ID_FIELD = "COD_CG"

OUT_CSV     = Path(r"D:\SALIDAS\clima_diario_por_lote.csv")
LOTE_ID_FIELD = "COD_CG"

# =========================
# NOMBRES DE TUS CARPETAS (tal cual)
# =========================
CARPETAS_VARIABLES = [
    "eto_sum",
    "humedad_relativa_mean",
    "indice_calor_max",
    "mojadura_mean",
    "precipitacion_sum",
    "radiacion_mean",
    "radiacion_sum",
    "temperatura_max",
    "temperatura_mean",
    "temperatura_min",
]

# =========================
# EXTRAER FECHA DEL NOMBRE DEL TIF
# =========================
DATE_PATTERNS = [
    re.compile(r"(\d{4}-\d{2}-\d{2})"),   # 2026-01-15
    re.compile(r"(\d{8})")               # 20260115
]

def parse_date_from_filename(name: str):
    """
    Espera nombres tipo: 2020-01-01.tif
    """
    stem = Path(name).stem  # "2020-01-01"
    try:
        return pd.to_datetime(stem, format="%Y-%m-%d", errors="raise").date()
    except Exception:
        return None

def ensure_same_crs(gdf: gpd.GeoDataFrame, raster_path: Path) -> gpd.GeoDataFrame:
    with rasterio.open(raster_path) as src:
        raster_crs = src.crs
    if gdf.crs != raster_crs:
        return gdf.to_crs(raster_crs)
    return gdf

def zonal_mean_for_raster(lotes_gdf, raster_path: Path) -> pd.DataFrame:
    """
    Devuelve DataFrame con [COD_CG, mean] para un raster.
    """
    zs = zonal_stats(
        vectors=lotes_gdf,
        raster=str(raster_path),
        stats=["mean"],        # <- usamos mean del raster dentro del polígono
        nodata=None,
        all_touched=False
    )
    df = pd.DataFrame(zs)
    df[LOTE_ID_FIELD] = lotes_gdf[LOTE_ID_FIELD].values
    return df

def main():
    # 1) Cargar lotes
    lotes = gpd.read_file(LOTES_PATH, layer=LOTES_LAYER) if LOTES_LAYER else gpd.read_file(LOTES_PATH)
    if LOTE_ID_FIELD not in lotes.columns:
        raise ValueError(f"No existe el campo {LOTE_ID_FIELD} en lotes. Columnas: {list(lotes.columns)}")

    lotes = lotes[[LOTE_ID_FIELD, "geometry"]].copy()
    lotes = lotes[lotes.geometry.notna() & ~lotes.geometry.is_empty].copy()

    resultados = []

    # 2) Recorrer años
    for year_dir in sorted([p for p in BASE_RASTERS.iterdir() if p.is_dir()]):
        print(f"\n=== Año: {year_dir.name} ===")

        # 3) Recorrer variables según tus carpetas
        for carpeta_var in CARPETAS_VARIABLES:
            var_dir = year_dir / carpeta_var
            if not var_dir.exists():
                print(f"  (skip) No existe: {var_dir}")
                continue

            rasters = sorted(var_dir.glob("*.tif"))
            if not rasters:
                print(f"  (skip) Sin .tif en: {var_dir}")
                continue

            print(f"  Variable: {carpeta_var} | Rasters: {len(rasters)}")

            for rpath in rasters:
                fecha = parse_date_from_filename(rpath.name)
                if fecha is None:
                    print(f"    (warn) No pude extraer fecha de: {rpath.name}")
                    continue
                
                for rpath in tqdm(rasters, desc=f"{year_dir} | {var_dir}", unit="tif"):
                    lotes_r = ensure_same_crs(lotes, rpath)

                    df_z = zonal_mean_for_raster(lotes_r, rpath)
                    df_z.rename(columns={"mean": carpeta_var}, inplace=True)
                    df_z["fecha"] = fecha
    
                    df_keep = df_z[[LOTE_ID_FIELD, "fecha", carpeta_var]].copy()
                    resultados.append(df_keep)

    if not resultados:
        print("No se generaron resultados. Revisa rutas.")
        return

    # 4) Merge a formato ancho (lote + fecha)
    df_all = resultados[0]
    for df_part in resultados[1:]:
        df_all = df_all.merge(df_part, on=[LOTE_ID_FIELD, "fecha"], how="outer")

    df_all.sort_values([LOTE_ID_FIELD, "fecha"], inplace=True)

    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    df_all.to_csv(OUT_CSV, index=False, encoding="utf-8")

    print("\n✅ Listo")
    print(f"Filas: {len(df_all)}")
    print(f"Salida: {OUT_CSV}")

if __name__ == "__main__":
    main()