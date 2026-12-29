import os
from pathlib import Path

import pandas as pd
import geopandas as gpd

from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne


# ============================================================
# 1. CONFIGURACIÓN
# ============================================================

ROOT = Path(__file__).resolve().parents[3]

RUTA_GEOGRAFICA = (
    ROOT / "data" / "raw" / "geografico"
    / "divisions-administratives-v2r2-20260120.gpkg"
)

CAPA_GEOGRAFICA = "_61_municipis-5000"

CRS_METRICO = "EPSG:25831"

VARIABLES_CLIMATICAS = [
    "temperatura_2m",
    "radiacion_solar_descendente",
    "precipitacion_total",
    "viento_componente_u_10m",
    "viento_componente_v_10m"
]

RENOMBRAR_VARIABLES = {
    "temperatura_2m": "temperatura_media_c",
    "radiacion_solar_descendente": "radiacion_solar_media_kwh_m2",
    "precipitacion_total": "precipitacion_media_mm",
    "viento_componente_u_10m": "viento_u_medio_kmh",
    "viento_componente_v_10m": "viento_v_medio_kmh"
}


# ============================================================
# 2. CONEXIÓN MONGODB
# ============================================================

load_dotenv(ROOT / ".env")

uri = os.getenv("MONGODB_URI")

if not uri:
    raise ValueError("No se ha encontrado MONGODB_URI.")

cliente = MongoClient(uri)

db_preprocessed = cliente["dataPreprocessed"]
db_transformed = cliente["dataTransformed"]

coleccion_clima = db_preprocessed["datos_climatologicos"]
coleccion_inmobiliario = db_preprocessed["datos_inmobiliarios"]

coleccion_clima_transformado = db_transformed["datos_climatologicos"]


# ============================================================
# 3. NORMALIZAR CÓDIGOS
# ============================================================

def normalizar_codigo(valor):

    if pd.isna(valor):
        return None

    valor = str(valor).strip()

    if valor.lower() in ["", "nan", "none", "null"]:
        return None

    valor = valor.removesuffix(".0")

    return valor.zfill(5)


# ============================================================
# 4. CARGAR MUNICIPIOS INMOBILIARIOS
# ============================================================


def cargar_municipios():

    print("\nCargando municipios inmobiliarios...")

    df_inmobiliario = pd.DataFrame(
        coleccion_inmobiliario.find(
            {},
            {"codigo_municipio": 1, "_id": 0}
        )
    )

    codigos = (
        df_inmobiliario["codigo_municipio"]
        .apply(normalizar_codigo)
        .dropna()
        .unique()
    )

    print("Municipios inmobiliarios:", len(codigos))

    municipios = gpd.read_file(
        RUTA_GEOGRAFICA,
        layer=CAPA_GEOGRAFICA
    )

    municipios["codigo_municipio"] = (
        municipios["CODIMUNI"]
        .astype(str)
        .str[:5]
        .apply(normalizar_codigo)
    )

    municipios = municipios[
        municipios["codigo_municipio"].isin(codigos)
    ].copy()

    municipios = municipios[
        ["codigo_municipio", "NOMMUNI", "geometry"]
    ].rename(
        columns={"NOMMUNI": "municipio"}
    )

    print("Polígonos encontrados:", len(municipios))

    return municipios


# ============================================================
# 5. CARGAR PERIODOS INMOBILIARIOS
# ============================================================

def cargar_periodos_inmobiliarios():

    print("\nCargando periodos inmobiliarios...")

    df = pd.DataFrame(
        coleccion_inmobiliario.find(
            {},
            {
                "codigo_municipio": 1,
                "anio": 1,
                "trimestre": 1,
                "_id": 0
            }
        )
    )

    df["codigo_municipio"] = (
        df["codigo_municipio"].apply(normalizar_codigo)
    )

    df["anio"] = pd.to_numeric(
        df["anio"], errors="coerce"
    )

    df["trimestre"] = pd.to_numeric(
        df["trimestre"], errors="coerce"
    )

    df = df.dropna(
        subset=["codigo_municipio", "anio", "trimestre"]
    )

    df["anio"] = df["anio"].astype(int)
    df["trimestre"] = df["trimestre"].astype(int)

    df = df.drop_duplicates(
        subset=["codigo_municipio", "anio", "trimestre"]
    )

    print("Combinaciones inmobiliarias:", len(df))
    print("Municipios:", df["codigo_municipio"].nunique())

    return df


# ============================================================
# 6. ASIGNAR COORDENADA ERA5-LAND MÁS CERCANA
# ============================================================

def asignar_coordenadas(municipios, df_clima):

    print("\nBuscando coordenada ERA5-Land más cercana...")

    coordenadas = (
        df_clima[["latitud", "longitud"]]
        .drop_duplicates()
        .dropna()
    )

    puntos = gpd.GeoDataFrame(
        coordenadas,
        geometry=gpd.points_from_xy(
            coordenadas["longitud"],
            coordenadas["latitud"]
        ),
        crs="EPSG:4326"
    )

    municipios_m = municipios.to_crs(CRS_METRICO)
    puntos_m = puntos.to_crs(CRS_METRICO)

    # Obtener un punto representativo dentro de cada municipio
    municipios_m["geometry"] = (
        municipios_m.geometry.representative_point()
    )

    # Buscar la coordenada ERA5-Land más cercana
    resultado = gpd.sjoin_nearest(
        municipios_m,
        puntos_m,
        how="left",
        distance_col="distancia_m"
    )

    mapa = pd.DataFrame(
        resultado.drop(
            columns=["geometry", "index_right"],
            errors="ignore"
        )
    )

    mapa["distancia_km"] = mapa["distancia_m"] / 1000

    mapa = mapa[
        [
            "codigo_municipio",
            "municipio",
            "latitud",
            "longitud",
            "distancia_km"
        ]
    ].copy()

    print("\n========== COBERTURA ESPACIAL ==========")
    print("Municipios asignados:", mapa["latitud"].notna().sum())
    print("Municipios sin coordenada:", mapa["latitud"].isna().sum())
    print("Distancia media:", round(mapa["distancia_km"].mean(), 2), "km")
    print("Distancia máxima:", round(mapa["distancia_km"].max(), 2), "km")

    print("\n10 municipios con mayor distancia:")
    print(
        mapa.nlargest(10, "distancia_km")[
            ["codigo_municipio", "municipio", "distancia_km"]
        ].to_string(index=False)
    )

    return mapa


# ============================================================
# 7. TRANSFORMAR DATOS CLIMATOLÓGICOS
# ============================================================

def transformar_climatologia(
    df_clima,
    mapa,
    periodos_inmobiliarios
):

    print("\nTransformando datos climatológicos...")

    df = df_clima.copy()

    # Convertir variables a formato numérico
    for columna in VARIABLES_CLIMATICAS:
        df[columna] = pd.to_numeric(
            df[columna],
            errors="coerce"
        )

    for columna in ["anio", "mes", "latitud", "longitud"]:
        df[columna] = pd.to_numeric(
            df[columna],
            errors="coerce"
        )

    # Eliminar registros sin identificación temporal o geográfica
    df = df.dropna(
        subset=["anio", "mes", "latitud", "longitud"]
    )

    # Relacionar cada coordenada con su municipio
    df = df.merge(
        mapa[
            [
                "codigo_municipio",
                "municipio",
                "latitud",
                "longitud"
            ]
        ],
        on=["latitud", "longitud"],
        how="inner"
    )

    print("Registros mensuales asignados:", len(df))

    # Agrupar por municipio, año y mes
    df_mensual = (
        df.groupby(
            ["codigo_municipio", "municipio", "anio", "mes"],
            as_index=False
        )[VARIABLES_CLIMATICAS]
        .mean()
    )

    # Calcular trimestre a partir del mes
    df_mensual["trimestre"] = (
        (df_mensual["mes"] - 1) // 3 + 1
    ).astype(int)

    # Agrupar por municipio, año y trimestre
    df_trimestral = (
        df_mensual.groupby(
            [
                "codigo_municipio",
                "municipio",
                "anio",
                "trimestre"
            ],
            as_index=False
        )[VARIABLES_CLIMATICAS]
        .mean()
    )

    # Renombrar variables
    df_trimestral = df_trimestral.rename(
        columns=RENOMBRAR_VARIABLES
    )

    # Conservar únicamente las combinaciones existentes
    # en los datos inmobiliarios

    df_trimestral["anio"] = df_trimestral["anio"].astype(int)
    df_trimestral["trimestre"] = df_trimestral["trimestre"].astype(int)

    df_trimestral = df_trimestral.merge(
        periodos_inmobiliarios,
        on=[
            "codigo_municipio",
            "anio",
            "trimestre"
        ],
        how="inner"
    )

    print("\n========== RESULTADO ==========")
    print("Registros mensuales:", len(df_mensual))
    print("Combinaciones inmobiliarias:", len(periodos_inmobiliarios))
    print("Registros trimestrales coincidentes:", len(df_trimestral))
    print("Municipios:", df_trimestral["codigo_municipio"].nunique())

    return df_trimestral


# ============================================================
# 8. ACTUALIZAR O INSERTAR EN MONGODB
# ============================================================

def guardar_datos(df_final):

    print("\nPreparando registros para MongoDB...")

    # Eliminar posibles duplicados dentro del resultado
    registros_unicos = {}

    for registro in df_final.to_dict("records"):

        clave = (
            registro["codigo_municipio"],
            registro["anio"],
            registro["trimestre"]
        )

        registros_unicos[clave] = registro

    registros = list(registros_unicos.values())

    print("Registros únicos para guardar:", len(registros))

    # Crear índice único compuesto
    coleccion_clima_transformado.create_index(
        [
            ("codigo_municipio", 1),
            ("anio", 1),
            ("trimestre", 1)
        ],
        unique=True
    )

    # Preparar operaciones de actualización o inserción
    operaciones = []

    for registro in registros:

        clave = {
            "codigo_municipio": registro["codigo_municipio"],
            "anio": registro["anio"],
            "trimestre": registro["trimestre"]
        }

        operaciones.append(
            UpdateOne(
                clave,
                {"$set": registro},
                upsert=True
            )
        )

    # Ejecutar operaciones
    if operaciones:

        resultado = coleccion_clima_transformado.bulk_write(
            operaciones,
            ordered=False
        )

        print("\n========== ALMACENAMIENTO ==========")
        print("Base de datos: dataTransformed")
        print("Colección: datos_climatologicos")

        print("Documentos insertados:", resultado.upserted_count)
        print("Documentos modificados:", resultado.modified_count)
        print("Documentos coincidentes:", resultado.matched_count)

    print("Total de documentos en MongoDB:", coleccion_clima_transformado.count_documents({}))


# ============================================================
# 9. EJECUCIÓN
# ============================================================

def ejecutar():
    print("\nTransformando datos climatológicos...")

    df_clima = pd.DataFrame(
        coleccion_clima.find({}, {"_id": 0})
    )

    print("Registros climatológicos:", len(df_clima))

    municipios = cargar_municipios()

    periodos_inmobiliarios = cargar_periodos_inmobiliarios()

    mapa = asignar_coordenadas(
        municipios,
        df_clima
    )

    df_final = transformar_climatologia(
        df_clima,
        mapa,
        periodos_inmobiliarios
    )

    print("\nPrimeros registros:")
    print(df_final.head())

    # Actualizar o insertar los datos transformados
    guardar_datos(df_final)

    return df_final, mapa


if __name__ == "__main__":

    try:
        cliente.admin.command("ping")
        df_final, mapa = ejecutar()

    finally:
        cliente.close()
