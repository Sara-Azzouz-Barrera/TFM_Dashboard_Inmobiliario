
from pathlib import Path

import numpy as np
import pandas as pd
import xarray as xr

from dotenv import load_dotenv
from pymongo import MongoClient, UpdateOne
import os


# --------------------------------------------------
# 1. RUTAS Y CONFIGURACIÓN
# --------------------------------------------------

# Directorio principal del proyecto
RUTA_PROYECTO = Path(__file__).resolve().parents[2]

# Archivo NetCDF descargado de ERA5-Land
RUTA_NETCDF = (
    RUTA_PROYECTO
    / "data"
    / "raw"
    / "climatologico"
    / "data_stream-moda.nc"
)

# Cargar variables de entorno del archivo .env
load_dotenv(RUTA_PROYECTO / ".env")

MONGODB_URI = os.getenv("MONGODB_URI")

BASE_DATOS = "dataSelection"
COLECCION = "datos_climatologicos"

TAMANO_LOTE = 1000


# --------------------------------------------------
# 2. VARIABLES CLIMÁTICAS
# --------------------------------------------------

VARIABLES = {
    "d2m": "temperatura_punto_rocio_2m",
    "t2m": "temperatura_2m",
    "ssrd": "radiacion_solar_descendente",
    "u10": "viento_componente_u_10m",
    "v10": "viento_componente_v_10m",
    "tp": "precipitacion_total"
}


# --------------------------------------------------
# 3. CONEXIÓN CON MONGODB
# --------------------------------------------------

def conectar_mongodb():

    if not MONGODB_URI:
        raise ValueError(
            "No se ha encontrado MONGODB_URI en el archivo .env"
        )

    cliente = MongoClient(MONGODB_URI)

    # Comprobar la conexión
    cliente.admin.command("ping")

    base_datos = cliente[BASE_DATOS]
    coleccion = base_datos[COLECCION]

    # Evitar duplicados por mes y punto geográfico
    coleccion.create_index(
        [
            ("anio", 1),
            ("mes", 1),
            ("latitud", 1),
            ("longitud", 1)
        ],
        unique=True
    )

    return cliente, coleccion


# --------------------------------------------------
# 4. CONVERSIÓN DE VALORES
# --------------------------------------------------

def obtener_valor(valor):

    if valor is None or not np.isfinite(valor):
        return None

    # Convertir el valor NumPy a un tipo compatible con MongoDB
    return float(valor)


# --------------------------------------------------
# 5. LECTURA DEL ARCHIVO NETCDF
# --------------------------------------------------

def procesar_archivo_netcdf(coleccion):

    if not RUTA_NETCDF.exists():
        raise FileNotFoundError(
            f"No se encuentra el archivo: {RUTA_NETCDF}"
        )

    operaciones = []
    total_registros = 0

    with xr.open_dataset(RUTA_NETCDF) as dataset:

        # Comprobar que existen todas las variables necesarias
        variables_faltantes = [
            variable
            for variable in VARIABLES
            if variable not in dataset.data_vars
        ]

        if variables_faltantes:
            raise ValueError(
                f"Faltan variables en el NetCDF: {variables_faltantes}"
            )

        # Obtener coordenadas
        fechas = dataset["valid_time"].values
        latitudes = dataset["latitude"].values
        longitudes = dataset["longitude"].values

        # Recorrer cada mes
        for indice_fecha, fecha in enumerate(fechas):

            fecha = pd.Timestamp(fecha)

            anio = fecha.year
            mes = fecha.month

            # Recorrer cada punto geográfico
            for indice_latitud, latitud in enumerate(latitudes):

                for indice_longitud, longitud in enumerate(longitudes):

                    registro = {
                        "anio": anio,
                        "mes": mes,
                        "latitud": float(latitud),
                        "longitud": float(longitud)
                    }

                    # Incorporar las seis variables climáticas
                    for variable_era5, nombre_mongo in VARIABLES.items():

                        valor = dataset[variable_era5].values[
                            indice_fecha,
                            indice_latitud,
                            indice_longitud
                        ]

                        registro[nombre_mongo] = obtener_valor(valor)

                    # Identificador único del registro
                    clave = {
                        "anio": anio,
                        "mes": mes,
                        "latitud": float(latitud),
                        "longitud": float(longitud)
                    }

                    # Insertar o actualizar el registro
                    operaciones.append(
                        UpdateOne(
                            clave,
                            {"$set": registro},
                            upsert=True
                        )
                    )

                    total_registros += 1

                    # Guardar los registros por lotes
                    if len(operaciones) >= TAMANO_LOTE:

                        coleccion.bulk_write(
                            operaciones,
                            ordered=False
                        )

                        operaciones.clear()

                        print(
                            f"Registros procesados: {total_registros}"
                        )

        # Guardar los registros restantes
        if operaciones:

            coleccion.bulk_write(
                operaciones,
                ordered=False
            )

    print("\nProceso de lectura e importación finalizado.")
    print(f"Total de registros procesados: {total_registros}")


# --------------------------------------------------
# 6. EJECUCIÓN PRINCIPAL
# --------------------------------------------------

def ejecutar():

    cliente = None

    try:
        cliente, coleccion = conectar_mongodb()

        print("Conexión con MongoDB establecida.")
        print("Iniciando lectura del archivo ERA5-Land...")

        procesar_archivo_netcdf(coleccion)

    finally:
        if cliente is not None:
            cliente.close()


if __name__ == "__main__":
    ejecutar()
