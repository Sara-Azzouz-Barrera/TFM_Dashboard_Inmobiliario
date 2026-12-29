import os
import time
import requests
import pandas as pd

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

# Consultar CartoCiudad
url = "https://www.cartociudad.es/geocoder/api/geocoder/reverseGeocode"

sesion = requests.Session()
sesion.headers.update({
    "User-Agent": "TFM-BigData/1.0",
    "Accept": "application/json"
})

resultados = []

for i, fila in coordenadas.iterrows():

    latitud = float(fila["latitud"])
    longitud = float(fila["longitud"])

    registro = {
        "latitud": latitud,
        "longitud": longitud,
        "municipio": None,
        "codigo_municipio": None,
        "provincia": None,
        "estado": None,
        "codigo_http": None
    }

    try:
        respuesta = sesion.get(
            url,
            params={
                "lat": latitud,
                "lon": longitud
            },
            timeout=30
        )

        registro["codigo_http"] = respuesta.status_code

        if respuesta.status_code == 200:

            datos = respuesta.json()

            registro["municipio"] = datos.get("muni")
            registro["codigo_municipio"] = datos.get("muniCode")
            registro["provincia"] = datos.get("province")
            registro["estado"] = datos.get("state")

        elif respuesta.status_code == 204:
            pass

        else:
            print(
                f"Error HTTP {respuesta.status_code}: "
                f"{latitud}, {longitud}"
            )

    except requests.RequestException as error:
        print(
            f"Error consultando {latitud}, {longitud}: {error}"
        )

    resultados.append(registro)

    if (i + 1) % 25 == 0:
        print(f"Consultadas {i + 1}/{len(coordenadas)} coordenadas")

    # Pausa para no saturar el servicio
    time.sleep(0.2)

# Crear DataFrame de resultados
df_resultados = pd.DataFrame(resultados)

# Resumen
correctas = df_resultados["codigo_municipio"].notna().sum()
sin_resultado = (df_resultados["codigo_http"] == 204).sum()

print("\n========== RESULTADOS ==========")
print("Total coordenadas:", len(df_resultados))
print("Coordenadas asignadas a un municipio:", correctas)
print("Coordenadas sin municipio:", sin_resultado)
print("Municipios encontrados:" + str(df_resultados[df_resultados["codigo_municipio"].notna()]["municipio"].nunique()))

cliente.close()
