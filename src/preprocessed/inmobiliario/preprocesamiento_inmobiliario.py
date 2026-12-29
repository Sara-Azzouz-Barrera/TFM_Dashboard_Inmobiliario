import os
import numpy as np
import pandas as pd

from pathlib import Path
from pymongo import MongoClient, UpdateOne
from dotenv import load_dotenv

from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.impute import SimpleImputer
from sklearn.preprocessing import OneHotEncoder

from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.model_selection import RandomizedSearchCV


# =====================================================
# CONFIGURACIÓN
# =====================================================

VARIABLES_ASOCIADAS = [
    "precio_total_miles_euros",
    "precio_medio_m2_construidos",
    "superficie_media_m2_construidos"
]

VARIABLES_OBJETIVO = [
    "precio_total_miles_euros",
    "superficie_media_m2_construidos"
]

CLAVES = [
    "codigo_municipio",
    "anio",
    "trimestre",
    "tipo_vivienda"
]

CATEGORICAS = [
    "codigo_municipio",
    "tipo_vivienda"
]

FEATURES_PRECIO = [
    "codigo_municipio",
    "tipo_vivienda",
    "anio",
    "trimestre",
    "numero_compraventas",
    "superficie_media_m2_construidos"
]

FEATURES_SUPERFICIE = [
    "codigo_municipio",
    "tipo_vivienda",
    "anio",
    "trimestre",
    "numero_compraventas",
    "precio_total_miles_euros"
]

PARAMETROS = {
    "modelo__n_estimators": [100, 200, 300],
    "modelo__max_features": ["sqrt", 0.7, 1.0],
    "modelo__min_samples_split": [2, 5, 10],
    "modelo__min_samples_leaf": [1, 2, 4],
    "modelo__max_depth": [None, 15, 25]
}

TAMANO_LOTE = 1000


# =====================================================
# 1. LECTURA DE DATA SELECTION
# =====================================================

def main():

    raiz_proyecto = Path(__file__).resolve().parents[3]

    load_dotenv(raiz_proyecto / ".env")

    uri = os.getenv("MONGODB_URI")

    if not uri:
        raise ValueError("No se ha encontrado MONGODB_URI.")

    cliente = MongoClient(uri)

    try:

        cliente.admin.command("ping")

        coleccion_origen = cliente[
            "dataSelection"
        ]["datos_inmobiliarios"]

        coleccion_destino = cliente[
            "dataPreprocessed"
        ]["datos_inmobiliarios"]

        registros = list(
            coleccion_origen.find({}, {"_id": 0})
        )

        if not registros:
            print("No se han encontrado registros.")
            return

        df = pd.DataFrame(registros)

        print("Registros iniciales:", len(df))


        # =====================================================
        # 2. TRATAMIENTO DE REGISTROS SIN COMPRAVENTAS
        # =====================================================

        df["numero_compraventas"] = pd.to_numeric(
            df["numero_compraventas"],
            errors="coerce"
        )

        df["numero_compraventas"] = (
            df["numero_compraventas"].fillna(0)
        )

        # Convertir las variables asociadas a formato numérico
        for variable in VARIABLES_ASOCIADAS:

            df[variable] = pd.to_numeric(
                df[variable],
                errors="coerce"
            )

        # Registros sin compraventas
        mask_sin_compraventas = (
            df["numero_compraventas"] == 0
        )

        # Asignar cero a las cuatro variables
        df.loc[
            mask_sin_compraventas,
            ["numero_compraventas"] + VARIABLES_ASOCIADAS
        ] = 0

        print(
            "Registros sin compraventas:",
            mask_sin_compraventas.sum()
        )


        # =====================================================
        # 3. CONVERSIÓN A ENTERO
        # =====================================================

        df["numero_compraventas"] = (
            df["numero_compraventas"].astype("int64")
        )


        # =====================================================
        # 4. IDENTIFICACIÓN DE REGISTROS SIN HISTÓRICO
        # =====================================================

        # Registros con compraventas superiores a cero
        df_analisis = df[
            df["numero_compraventas"] > 0
        ].copy()

        # Identificar variables ausentes o iguales a cero
        mascara_ausentes = (
            df_analisis[VARIABLES_ASOCIADAS].isna() |
            (df_analisis[VARIABLES_ASOCIADAS] == 0)
        )

        indices_eliminar = []

        # Agrupar por municipio y tipo de vivienda
        for (codigo, tipo), grupo in df_analisis.groupby(
            ["codigo_municipio", "tipo_vivienda"]
        ):

            # Histórico completo del municipio y tipología
            historico = grupo

            # Comprobar cada registro del grupo
            for indice, ausencias in mascara_ausentes.loc[grupo.index].iterrows():

                # Identificar las variables ausentes del registro
                variables_faltantes = [
                    variable
                    for variable in VARIABLES_ASOCIADAS
                    if ausencias[variable]
                ]

                # No comprobar registros completos
                if not variables_faltantes:
                    continue

                # Buscar un registro donde todas las variables
                # ausentes estén disponibles simultáneamente
                historico_valido = (
                    historico[variables_faltantes].notna() &
                    (historico[variables_faltantes] != 0)
                ).all(axis=1)

                # Si no existe histórico válido, eliminar ese registro
                if not historico_valido.any():
                    indices_eliminar.append(indice)

        # Eliminar únicamente los registros sin histórico
        registros_eliminados = len(indices_eliminar)

        df = df.drop(index=indices_eliminar).copy()

        print("Registros eliminados por falta de histórico:", registros_eliminados)
        print("Registros restantes:", len(df))


        # =====================================================
        # 5. IMPUTACIÓN MEDIANTE MACHINE LEARNING
        # =====================================================

        # Trabajar sobre una copia
        df = df.copy()

        # Convertir los ceros en ausentes únicamente cuando
        # existen compraventas
        mask_compraventas = (
            df["numero_compraventas"] > 0
        )

        for variable in VARIABLES_OBJETIVO + [
            "precio_medio_m2_construidos"
        ]:

            df.loc[
                mask_compraventas & (df[variable] == 0),
                variable
            ] = np.nan

        def entrenar_e_imputar(
            df,
            variable,
            features,
            modelo
        ):

            # Datos conocidos para entrenar
            datos_train = df.loc[
                (df["numero_compraventas"] > 0) &
                df[variable].notna() &
                (df[variable] > 0)
            ]

            # Registros pendientes de imputación
            datos_imputar = df.loc[
                (df["numero_compraventas"] > 0) &
                df[variable].isna()
            ]

            if datos_train.empty:
                raise ValueError(
                    f"No hay datos conocidos para {variable}."
                )

            if datos_imputar.empty:

                print(
                    f"{variable}: no necesita imputación."
                )

                return df

            X_train = datos_train[features].copy()
            y_train = datos_train[variable]

            X_imputar = datos_imputar[features].copy()

            # Preprocesamiento
            columnas_categoricas = [
                c for c in CATEGORICAS if c in features
            ]

            columnas_numericas = [
                c for c in features
                if c not in columnas_categoricas
            ]

            preprocesador = ColumnTransformer([
                (
                    "numericas",
                    SimpleImputer(strategy="median"),
                    columnas_numericas
                ),
                (
                    "categoricas",
                    Pipeline([
                        (
                            "imputador",
                            SimpleImputer(
                                strategy="most_frequent"
                            )
                        ),
                        (
                            "codificador",
                            OneHotEncoder(
                                handle_unknown="ignore"
                            )
                        )
                    ]),
                    columnas_categoricas
                )
            ])

            pipeline = Pipeline([
                ("preprocesamiento", preprocesador),
                ("modelo", modelo)
            ])

            # Búsqueda aleatoria de hiperparámetros
            busqueda = RandomizedSearchCV(
                estimator=pipeline,
                param_distributions=PARAMETROS,
                n_iter=15,
                scoring="neg_mean_absolute_error",
                cv=3,
                n_jobs=-1,
                random_state=42
            )

            busqueda.fit(X_train, y_train)

            # Predecir valores ausentes
            predicciones = busqueda.predict(X_imputar)

            # Evitar valores negativos
            predicciones = np.maximum(predicciones, 0)

            df.loc[
                datos_imputar.index,
                variable
            ] = predicciones

            print(f"\n{variable}")
            print(
                "Registros imputados:",
                len(datos_imputar)
            )
            print(
                "Mejores parámetros:",
                busqueda.best_params_
            )

            return df


        # ExtraTrees para precio total
        df = entrenar_e_imputar(
            df,
            "precio_total_miles_euros",
            FEATURES_PRECIO,
            ExtraTreesRegressor(
                random_state=42,
                n_jobs=1
            )
        )

        # Random Forest para superficie media
        df = entrenar_e_imputar(
            df,
            "superficie_media_m2_construidos",
            FEATURES_SUPERFICIE,
            RandomForestRegressor(
                random_state=42,
                n_jobs=1
            )
        )


        # =====================================================
        # 6. CÁLCULO DEL PRECIO MEDIO POR M²
        # =====================================================

        mask_formula = (
            (df["numero_compraventas"] > 0) &
            (df["precio_total_miles_euros"] > 0) &
            (df["superficie_media_m2_construidos"] > 0)
        )

        df.loc[
            mask_formula,
            "precio_medio_m2_construidos"
        ] = (
            df.loc[
                mask_formula,
                "precio_total_miles_euros"
            ] * 1000 /
            df.loc[
                mask_formula,
                "superficie_media_m2_construidos"
            ]
        )


        # =====================================================
        # 7. COMPROBACIÓN Y ALMACENAMIENTO
        # =====================================================

        print("\nValores ausentes restantes:")

        print(
            df[
                VARIABLES_ASOCIADAS
            ].isna().sum()
        )

        print("\nRegistros finales:", len(df))

        print(
            "Registros con compraventas:",
            (df["numero_compraventas"] > 0).sum()
        )

        # Comprobar que no quedan ausentes
        if df[VARIABLES_ASOCIADAS].isna().any().any():
            raise ValueError(
                "Quedan valores ausentes en las variables inmobiliarias."
            )

        # Comprobar la clave única
        if df.duplicated(CLAVES).any():
            raise ValueError(
                "Existen registros duplicados para la clave inmobiliaria."
            )

        # Preparar registros para MongoDB
        df = df.drop(columns=["_id"], errors="ignore")

        registros_finales = (
            df.astype(object)
            .where(pd.notna(df), None)
            .to_dict("records")
        )

        # Índice único para evitar duplicados
        coleccion_destino.create_index(
            [
                ("codigo_municipio", 1),
                ("anio", 1),
                ("trimestre", 1),
                ("tipo_vivienda", 1)
            ],
            unique=True
        )

        # Actualizar o insertar datos procesados
        operaciones = []

        total_actualizados = 0
        total_insertados = 0

        for registro in registros_finales:

            clave = {
                "codigo_municipio": registro["codigo_municipio"],
                "anio": registro["anio"],
                "trimestre": registro["trimestre"],
                "tipo_vivienda": registro["tipo_vivienda"]
            }

            operaciones.append(
                UpdateOne(
                    clave,
                    {"$set": registro},
                    upsert=True
                )
            )

            # Guardar por lotes
            if len(operaciones) >= TAMANO_LOTE:

                resultado = coleccion_destino.bulk_write(
                    operaciones,
                    ordered=False
                )

                total_actualizados += resultado.modified_count
                total_insertados += resultado.upserted_count

                operaciones.clear()

        # Guardar registros restantes
        if operaciones:

            resultado = coleccion_destino.bulk_write(
                operaciones,
                ordered=False
            )

            total_actualizados += resultado.modified_count
            total_insertados += resultado.upserted_count

        print("\nPreprocesamiento inmobiliario finalizado.")

        print("Registros procesados:", len(registros_finales))
        print("Registros insertados:", total_insertados)
        print("Registros actualizados:", total_actualizados)
        print("Documentos totales en destino:", coleccion_destino.count_documents({}))

    finally:
        cliente.close()


if __name__ == "__main__":
    main()
