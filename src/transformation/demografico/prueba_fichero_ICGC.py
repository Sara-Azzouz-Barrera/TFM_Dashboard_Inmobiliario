import os
import re
import unicodedata
from pathlib import Path

import geopandas as gpd
import pandas as pd

from dotenv import load_dotenv
from pymongo import MongoClient


# ============================================================
# 1. CONFIGURACIÓN
# ============================================================

ROOT = Path(__file__).resolve().parents[3]

RUTA_GEOGRAFICA = (
    ROOT / "data/raw/geografico/"
    "divisions-administratives-v2r2-20260120.gpkg"
)

CAPA_MUNICIPIOS = "_61_municipis-5000"


# ============================================================
# 2. CONEXIÓN MONGODB
# ============================================================

load_dotenv(ROOT / ".env")

uri = os.getenv("MONGODB_URI")

if not uri:
    raise ValueError("No se ha encontrado MONGODB_URI.")

cliente = MongoClient(uri)

coleccion_demografica = (
    cliente["dataPreprocessed"]["datos_demograficos"]
)


# ============================================================
# 3. NORMALIZAR NOMBRES
# ============================================================

def normalizar_municipio(nombre):

    nombre = str(nombre).strip().lower()

    nombre = unicodedata.normalize("NFD", nombre)

    nombre = "".join(
        caracter
        for caracter in nombre
        if unicodedata.category(caracter) != "Mn"
    )

    nombre = re.sub(r"[^a-z0-9]", "", nombre)

    return nombre


# ============================================================
# 4. CARGAR MUNICIPIOS DEL ICGC
# ============================================================

print("\nCargando municipios del ICGC...")

municipios_icgc = gpd.read_file(
    RUTA_GEOGRAFICA,
    layer=CAPA_MUNICIPIOS
)

municipios_icgc["municipio_normalizado"] = (
    municipios_icgc["NOMMUNI"].apply(normalizar_municipio)
)

municipios_icgc["codigo_municipio"] = (
    municipios_icgc["CODIMUNI"].astype(str).str[:5]
)

df_icgc = municipios_icgc[
    ["NOMMUNI", "codigo_municipio", "municipio_normalizado"]
].drop_duplicates()

print("Municipios ICGC:", len(df_icgc))


# ============================================================
# 5. CARGAR DATOS DEMOGRÁFICOS
# ============================================================

print("\nCargando datos demográficos...")

datos = list(
    coleccion_demografica.find(
        {},
        {"_id": 0, "municipio": 1}
    )
)

df_demograficos = pd.DataFrame(datos)

municipios_demograficos = (
    df_demograficos[["municipio"]]
    .drop_duplicates()
    .copy()
)

municipios_demograficos["municipio_normalizado"] = (
    municipios_demograficos["municipio"].apply(normalizar_municipio)
)

print("Municipios demográficos:", len(municipios_demograficos))


# ============================================================
# 6. COMPARAR MUNICIPIOS
# ============================================================

print("\nComparando municipios...")

resultado = municipios_demograficos.merge(
    df_icgc,
    on="municipio_normalizado",
    how="left"
)

coincidentes = resultado[
    resultado["codigo_municipio"].notna()
]

no_coincidentes = resultado[
    resultado["codigo_municipio"].isna()
]


# ============================================================
# 7. RESULTADOS
# ============================================================

print("\n========== RESULTADOS ==========")

print("Municipios ICGC:", len(df_icgc))
print("Municipios demográficos:", len(municipios_demograficos))
print("Municipios coincidentes:", len(coincidentes))
print("Municipios sin correspondencia:", len(no_coincidentes))

print("\nMunicipios sin correspondencia:")

print(no_coincidentes["municipio"].to_string(index=False))


# ============================================================
# 8. CERRAR CONEXIÓN
# ============================================================

cliente.close()
