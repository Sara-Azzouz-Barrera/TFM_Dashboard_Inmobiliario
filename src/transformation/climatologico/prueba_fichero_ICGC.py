import os
import pandas as pd
import geopandas as gpd

from dotenv import load_dotenv
from pymongo import MongoClient

# Conexión MongoDB
load_dotenv()

cliente = MongoClient(os.getenv("MONGODB_URI"))
coleccion = cliente["dataPreprocessed"]["datos_climatologicos"]

# Obtener coordenadas únicas
df = pd.DataFrame(
    coleccion.find(
        {},
        {"latitud": 1, "longitud": 1, "_id": 0}
    )
)

df["latitud"] = pd.to_numeric(df["latitud"], errors="coerce")
df["longitud"] = pd.to_numeric(df["longitud"], errors="coerce")

coordenadas = (
    df[["latitud", "longitud"]]
    .dropna()
    .drop_duplicates()
    .reset_index(drop=True)
)

print("Coordenadas únicas:", len(coordenadas))

# Cargar polígonos municipales del ICGC
ruta_gpkg = (
    "data/raw/geografico/"
    "divisions-administratives-v2r2-20260120.gpkg"
)

municipios = gpd.read_file(
    ruta_gpkg,
    layer="_61_municipis-5000"
)

# Crear puntos a partir de las coordenadas
puntos = gpd.GeoDataFrame(
    coordenadas.copy(),
    geometry=gpd.points_from_xy(
        coordenadas["longitud"],
        coordenadas["latitud"]
    ),
    crs="EPSG:4326"
)

# Transformar coordenadas al sistema de referencia de los municipios
puntos = puntos.to_crs(municipios.crs)

# Asignar cada punto al municipio que contiene su ubicación
cruce = gpd.sjoin(
    puntos,
    municipios[["CODIMUNI", "NOMMUNI", "geometry"]],
    how="left",
    predicate="within"
)

# Crear DataFrame de resultados
df_resultados = pd.DataFrame({
    "latitud": cruce["latitud"],
    "longitud": cruce["longitud"],
    "municipio": cruce["NOMMUNI"],
    "codigo_icgc": cruce["CODIMUNI"],
    "codigo_municipio": cruce["CODIMUNI"].astype("string").str[:5],
    "estado": cruce["CODIMUNI"].notna().map({
        True: "Encontrado",
        False: "Sin resultado"
    })
})

# Resumen
correctas = df_resultados["codigo_municipio"].notna().sum()
sin_resultado = df_resultados["codigo_municipio"].isna().sum()

print("\n========== RESULTADOS ==========")
print("Total coordenadas:", len(coordenadas))
print("Coordenadas asignadas a un municipio:", correctas)
print("Coordenadas sin municipio:", sin_resultado)
print("Municipios encontrados:" + str(df_resultados[df_resultados["codigo_municipio"].notna()]["municipio"].nunique()))

cliente.close()