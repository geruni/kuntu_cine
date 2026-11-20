// Generado por guiones/generar_api.mjs desde docs/api/openapi.json. No se edita a mano.
export interface paths {
    "/api/v1/salud/vivo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** El proceso responde (publica) */
        get: operations["vivo_api_v1_salud_vivo_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/salud/listo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** PostgreSQL y Redis responden (publica) */
        get: operations["listo_api_v1_salud_listo_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/eventos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Flujo SSE de eventos en vivo (con sesion; E08 §3) */
        get: operations["eventos_api_v1_eventos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/codigos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pedir Codigo */
        post: operations["pedir_codigo_api_v1_autenticacion_codigos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/sesiones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ingresar */
        post: operations["ingresar_api_v1_autenticacion_sesiones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cuentas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Registrar */
        post: operations["registrar_api_v1_cuentas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/passkeys/registro/opciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Opciones Registro Passkey */
        post: operations["opciones_registro_passkey_api_v1_autenticacion_passkeys_registro_opciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/passkeys/registro": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Registrar Passkey */
        post: operations["registrar_passkey_api_v1_autenticacion_passkeys_registro_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/passkeys/acceso/opciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Opciones Acceso Passkey */
        post: operations["opciones_acceso_passkey_api_v1_autenticacion_passkeys_acceso_opciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/passkeys/acceso": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Acceder Con Passkey */
        post: operations["acceder_con_passkey_api_v1_autenticacion_passkeys_acceso_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/passkeys": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Passkeys */
        get: operations["mis_passkeys_api_v1_yo_passkeys_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/passkeys/{passkey_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Borrar Passkey */
        delete: operations["borrar_passkey_api_v1_yo_passkeys__passkey_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/sesiones/actual": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Salir */
        delete: operations["salir_api_v1_autenticacion_sesiones_actual_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Yo */
        get: operations["yo_api_v1_yo_get"];
        put?: never;
        post?: never;
        /** Borrar Cuenta */
        delete: operations["borrar_cuenta_api_v1_yo_delete"];
        options?: never;
        head?: never;
        /** Cambiar Yo */
        patch: operations["cambiar_yo_api_v1_yo_patch"];
        trace?: never;
    };
    "/api/v1/yo/sesiones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Sesiones */
        get: operations["mis_sesiones_api_v1_yo_sesiones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/sesiones/{sesion_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Cerrar Otra */
        delete: operations["cerrar_otra_api_v1_yo_sesiones__sesion_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/consentimientos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Consentimientos */
        get: operations["mis_consentimientos_api_v1_yo_consentimientos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/consentimientos/marketing": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Cambiar Marketing */
        put: operations["cambiar_marketing_api_v1_yo_consentimientos_marketing_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/datos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Mis Datos
         * @description E07 §3, E10 §7.2: un archivo JSON con todo lo del titular. Lleva datos personales
         *     descifrados: nadie en el camino debe guardarlo (``private, no-store``).
         */
        get: operations["mis_datos_api_v1_yo_datos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/documentos-legales/{tipo}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Documento Legal */
        get: operations["documento_legal_api_v1_documentos_legales__tipo__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/personal/sesiones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Ingresar Personal */
        post: operations["ingresar_personal_api_v1_autenticacion_personal_sesiones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/personal/totp/enrolamiento": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Enrolar Totp */
        post: operations["enrolar_totp_api_v1_autenticacion_personal_totp_enrolamiento_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/autenticacion/personal/totp/verificacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Verificar Totp */
        post: operations["verificar_totp_api_v1_autenticacion_personal_totp_verificacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/contrasena": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Cambiar Contrasena */
        put: operations["cambiar_contrasena_api_v1_yo_contrasena_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/personal": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Personal */
        get: operations["listar_personal_api_v1_admin_personal_get"];
        put?: never;
        /** Crear Personal */
        post: operations["crear_personal_api_v1_admin_personal_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/personal/{cuenta_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Personal */
        patch: operations["modificar_personal_api_v1_admin_personal__cuenta_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/personal/{cuenta_id}/restablecimiento-mfa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Restablecer Mfa */
        post: operations["restablecer_mfa_api_v1_admin_personal__cuenta_id__restablecimiento_mfa_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/sedes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Sedes */
        get: operations["listar_sedes_api_v1_admin_sedes_get"];
        put?: never;
        /** Crear Sede */
        post: operations["crear_sede_api_v1_admin_sedes_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/sedes/{sede_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Sede */
        patch: operations["modificar_sede_api_v1_admin_sedes__sede_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/peliculas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Peliculas */
        get: operations["listar_peliculas_api_v1_admin_peliculas_get"];
        put?: never;
        /** Crear Pelicula */
        post: operations["crear_pelicula_api_v1_admin_peliculas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/peliculas/{pelicula_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Pelicula */
        patch: operations["modificar_pelicula_api_v1_admin_peliculas__pelicula_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/salas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Salas */
        get: operations["listar_salas_api_v1_admin_salas_get"];
        put?: never;
        /** Crear Sala */
        post: operations["crear_sala_api_v1_admin_salas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/salas/{sala_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Sala */
        patch: operations["modificar_sala_api_v1_admin_salas__sala_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/salas/{sala_id}/asientos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Reemplazar Asientos */
        put: operations["reemplazar_asientos_api_v1_admin_salas__sala_id__asientos_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/funciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Funciones */
        get: operations["listar_funciones_api_v1_admin_funciones_get"];
        put?: never;
        /** Crear Funcion */
        post: operations["crear_funcion_api_v1_admin_funciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/funciones/{funcion_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Funcion */
        patch: operations["modificar_funcion_api_v1_admin_funciones__funcion_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/funciones/{funcion_id}/cancelacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancelar Funcion
         * @description ``202 {funcion_id, estado, compras_afectadas}``: avisos y opciones van en segundo plano.
         */
        post: operations["cancelar_funcion_api_v1_admin_funciones__funcion_id__cancelacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/funciones/{funcion_id}/reprogramacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reprogramar Funcion
         * @description ``201`` con la funcion nueva (S-20).
         */
        post: operations["reprogramar_funcion_api_v1_admin_funciones__funcion_id__reprogramacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sedes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Sedes */
        get: operations["sedes_api_v1_sedes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/cartelera": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Cartelera */
        get: operations["cartelera_api_v1_cartelera_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/peliculas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Peliculas */
        get: operations["peliculas_api_v1_peliculas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/peliculas/{pelicula_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ficha */
        get: operations["ficha_api_v1_peliculas__pelicula_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/funciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Funciones */
        get: operations["funciones_api_v1_funciones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/funciones/{funcion_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Detalle */
        get: operations["detalle_api_v1_funciones__funcion_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/funciones/{funcion_id}/mapa": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Mapa
         * @description Sin cache: cada lectura es el estado de este instante (E07 §4.2).
         */
        get: operations["mapa_api_v1_funciones__funcion_id__mapa_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/funciones/{funcion_id}/sugerencias": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Sugerencias
         * @description No aparta: el cliente acepta con ``POST /apartados`` (E09 §14).
         */
        post: operations["sugerencias_api_v1_funciones__funcion_id__sugerencias_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/tipos-entrada": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Tipos */
        get: operations["listar_tipos_api_v1_admin_tipos_entrada_get"];
        put?: never;
        /** Crear Tipo */
        post: operations["crear_tipo_api_v1_admin_tipos_entrada_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/tipos-entrada/{codigo}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Modificar Tipo */
        put: operations["modificar_tipo_api_v1_admin_tipos_entrada__codigo__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/versiones-precios": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Versiones */
        get: operations["listar_versiones_api_v1_admin_versiones_precios_get"];
        put?: never;
        /** Crear Borrador */
        post: operations["crear_borrador_api_v1_admin_versiones_precios_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/versiones-precios/{version_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Obtener Version */
        get: operations["obtener_version_api_v1_admin_versiones_precios__version_id__get"];
        /** Guardar Version */
        put: operations["guardar_version_api_v1_admin_versiones_precios__version_id__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/versiones-precios/{version_id}/simulacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Simular */
        post: operations["simular_api_v1_admin_versiones_precios__version_id__simulacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/versiones-precios/{version_id}/publicacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Publicar */
        post: operations["publicar_api_v1_admin_versiones_precios__version_id__publicacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/apartados": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Apartar */
        post: operations["apartar_api_v1_apartados_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/apartados/{apartado_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Obtener */
        get: operations["obtener_api_v1_apartados__apartado_id__get"];
        put?: never;
        post?: never;
        /** Cancelar */
        delete: operations["cancelar_api_v1_apartados__apartado_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/compras": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Crear Compra */
        post: operations["crear_compra_api_v1_compras_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/compras/{compra_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ver Compra */
        get: operations["ver_compra_api_v1_compras__compra_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/compras/{compra_id}/pagos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pagar
         * @description Sin ``SesionBD``: cada paso abre y confirma su propia transaccion, y la pasarela se llama
         *     con ninguna abierta (E09 §5.1). La sesion tambien se valida aparte (``ConSesionAparte``).
         */
        post: operations["pagar_api_v1_compras__compra_id__pagos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/compras/{compra_id}/cancelacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancelar Compra
         * @description RF-CLI-16. No llama a la pasarela: crea el reembolso y lo envia ``procesar_reembolsos``.
         */
        post: operations["cancelar_compra_api_v1_compras__compra_id__cancelacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/compras": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Compras */
        get: operations["mis_compras_api_v1_yo_compras_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/opciones-cancelacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Opciones */
        get: operations["mis_opciones_api_v1_yo_opciones_cancelacion_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/opciones-cancelacion/{opcion_id}/eleccion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Elegir Opcion
         * @description ``200 opcion``. ``cambio`` no cobra nada (S-21).
         */
        post: operations["elegir_opcion_api_v1_opciones_cancelacion__opcion_id__eleccion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/compras": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Buscar En Taquilla
         * @description RF-TAQ-03: una compra de la sede por su codigo ``KC-…``.
         */
        get: operations["buscar_en_taquilla_api_v1_taquilla_compras_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/reembolsos/{reembolso_id}/pago-en-efectivo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pagar Reembolso En Efectivo
         * @description RN-27: entrega en efectivo un reembolso ``pendiente_en_taquilla`` (una sola vez).
         */
        post: operations["pagar_reembolso_en_efectivo_api_v1_taquilla_reembolsos__reembolso_id__pago_en_efectivo_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/entradas/{entrada_id}/regularizacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Regularizar
         * @description RN-17: ``201 compra`` (origen ``regularizacion``) o ``200 entrada`` si la diferencia es 0.
         */
        post: operations["regularizar_api_v1_taquilla_entradas__entrada_id__regularizacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reembolsos-manuales": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Reembolso Manual
         * @description Crea el reembolso ``pendiente`` (lo envia ``procesar_reembolsos``; sin pasarela aqui).
         */
        post: operations["reembolso_manual_api_v1_admin_reembolsos_manuales_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/turnos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Abrir */
        post: operations["abrir_api_v1_taquilla_turnos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/turnos/actual": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Actual */
        get: operations["actual_api_v1_taquilla_turnos_actual_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/taquilla/turnos/actual/cierre": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cerrar */
        post: operations["cerrar_api_v1_taquilla_turnos_actual_cierre_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/dispositivos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Registrar Dispositivo */
        post: operations["registrar_dispositivo_api_v1_ingreso_dispositivos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/funciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Funciones */
        get: operations["funciones_api_v1_ingreso_funciones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/manifiesto": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Manifiesto */
        get: operations["manifiesto_api_v1_ingreso_manifiesto_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/validaciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Validar */
        post: operations["validar_api_v1_ingreso_validaciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/sincronizaciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Sincronizar */
        post: operations["sincronizar_api_v1_ingreso_sincronizaciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/ingreso/latidos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Latido */
        post: operations["latido_api_v1_ingreso_latidos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sedes/{sede_id}/aforo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Aforo */
        get: operations["aforo_api_v1_sedes__sede_id__aforo_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/sedes/{sede_id}/lectores": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Lectores */
        get: operations["lectores_api_v1_sedes__sede_id__lectores_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/filas/{ambito}/turnos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Pedir Turno */
        post: operations["pedir_turno_api_v1_filas__ambito__turnos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/filas/{ambito}/turnos/mio": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mi Turno */
        get: operations["mi_turno_api_v1_filas__ambito__turnos_mio_get"];
        put?: never;
        post?: never;
        /** Dejar Turno */
        delete: operations["dejar_turno_api_v1_filas__ambito__turnos_mio_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/filas/{ambito}/estado": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Estado Fila */
        get: operations["estado_fila_api_v1_filas__ambito__estado_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/preventas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar Preventas */
        get: operations["listar_preventas_api_v1_admin_preventas_get"];
        put?: never;
        /** Crear Preventa */
        post: operations["crear_preventa_api_v1_admin_preventas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/preventas/{preventa_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        /** Modificar Preventa */
        patch: operations["modificar_preventa_api_v1_admin_preventas__preventa_id__patch"];
        trace?: never;
    };
    "/api/v1/admin/preventas/{preventa_id}/ritmo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Cambiar Ritmo */
        put: operations["cambiar_ritmo_api_v1_admin_preventas__preventa_id__ritmo_put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/preventas/{preventa_id}/cierre": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Cerrar Preventa */
        post: operations["cerrar_preventa_api_v1_admin_preventas__preventa_id__cierre_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/entradas/llaves-publicas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Llaves Publicas */
        get: operations["llaves_publicas_api_v1_entradas_llaves_publicas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/entradas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mis Entradas */
        get: operations["mis_entradas_api_v1_yo_entradas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/entradas/{entrada_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Entrada
         * @description Dueno, o ``taquilla.vender`` de la sede de la funcion (RF-TAQ-03). La sede se lee de la
         *     base. Para un cliente, una entrada ajena no existe (V01 §5).
         */
        get: operations["entrada_api_v1_entradas__entrada_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/compras/{compra_id}/comprobantes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** De Compra */
        get: operations["de_compra_api_v1_compras__compra_id__comprobantes_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/comprobantes/{comprobante_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ver */
        get: operations["ver_api_v1_comprobantes__comprobante_id__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/comprobantes/{comprobante_id}/pdf": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Ver Pdf */
        get: operations["ver_pdf_api_v1_comprobantes__comprobante_id__pdf_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/notificaciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Bandeja */
        get: operations["bandeja_api_v1_yo_notificaciones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/notificaciones/{notificacion_id}/lectura": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Leer
         * @description Idempotente; una notificacion ajena no existe (V01 §5).
         */
        post: operations["leer_api_v1_yo_notificaciones__notificacion_id__lectura_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/aprobaciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar */
        get: operations["listar_api_v1_admin_aprobaciones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/aprobaciones/{solicitud_id}/aprobacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Aprobar */
        post: operations["aprobar_api_v1_admin_aprobaciones__solicitud_id__aprobacion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/aprobaciones/{solicitud_id}/rechazo": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Rechazar */
        post: operations["rechazar_api_v1_admin_aprobaciones__solicitud_id__rechazo_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/webhooks/pasarela/{pasarela}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Aviso Pasarela */
        post: operations["aviso_pasarela_api_v1_webhooks_pasarela__pasarela__post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/conciliacion/diferencias": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Diferencias */
        get: operations["diferencias_api_v1_admin_conciliacion_diferencias_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/conciliacion/ejecuciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Ejecutar Conciliacion
         * @description Concilia ese dia ya (la misma ``conciliar_dia`` del trabajo de las 03:00). Sin
         *     ``SesionBD``: la pasarela se consulta sin ninguna transaccion abierta (E03 §7.1). Un dia
         *     futuro no tiene nada que conciliar → ``VALIDACION``; hoy se acepta (lo ocurrido hasta ahora).
         */
        post: operations["ejecutar_conciliacion_api_v1_admin_conciliacion_ejecuciones_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/conciliacion/diferencias/{diferencia_id}/resolucion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Resolver Diferencia */
        post: operations["resolver_diferencia_api_v1_admin_conciliacion_diferencias__diferencia_id__resolucion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reembolsos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Reembolsos */
        get: operations["reembolsos_api_v1_admin_reembolsos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reventas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Publicar */
        post: operations["publicar_api_v1_reventas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reventas/{oferta_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /** Retirar */
        delete: operations["retirar_api_v1_reventas__oferta_id__delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/reventas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Mias */
        get: operations["mias_api_v1_yo_reventas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/funciones/{funcion_id}/reventas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** De Funcion */
        get: operations["de_funcion_api_v1_funciones__funcion_id__reventas_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reventas/{oferta_id}/compras": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /** Comprar */
        post: operations["comprar_api_v1_reventas__oferta_id__compras_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/funciones/{funcion_id}/bloqueos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Bloquear
         * @description ``200 {funcion_id, asientos: [{asiento_id, estado, version}]}``; ``ASIENTO_NO_DISPONIBLE``
         *     si alguno no esta ``libre`` (todo o nada).
         */
        post: operations["bloquear_api_v1_admin_funciones__funcion_id__bloqueos_post"];
        /**
         * Desbloquear
         * @description ``bloqueado → libre``. ``ESTADO_INVALIDO`` si alguno no esta bloqueado por operaciones (los
         *     de una cortesia pendiente se sueltan al resolverla).
         */
        delete: operations["desbloquear_api_v1_admin_funciones__funcion_id__bloqueos_delete"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/cortesias": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Listar
         * @description ``{items: [cortesia]}``; cada cortesia ``emitida`` trae sus ``entradas`` con ``token_qr``.
         */
        get: operations["listar_api_v1_admin_cortesias_get"];
        put?: never;
        /**
         * Emitir
         * @description ``201 cortesia`` (``emitida``, con ``entradas``) o ``202 {codigo: "REQUIERE_APROBACION",
         *     solicitud_aprobacion_id, cortesia_id}``.
         */
        post: operations["emitir_api_v1_admin_cortesias_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/alertas-antifraude": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Listar
         * @description La mas nueva primero.
         */
        get: operations["listar_api_v1_admin_alertas_antifraude_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/alertas-antifraude/{alerta_id}/revision": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Revisar
         * @description ``abierta → revisada``; idempotente. Sin cuerpo (E07 §14 no lo define).
         */
        post: operations["revisar_api_v1_admin_alertas_antifraude__alerta_id__revision_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reportes/{tipo}.csv": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Reporte Csv */
        get: operations["reporte_csv_api_v1_admin_reportes__tipo__csv_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/panel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Panel
         * @description RF-GER-12. ``desde``/``hasta``: dias de Lima incluidos; filtran la fecha de venta o la de
         *     la funcion segun la parte (``reportes/panel.py``).
         */
        get: operations["panel_api_v1_admin_panel_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/auditoria": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Consultar Auditoria
         * @description Del registro mas reciente al mas antiguo; ``desde``/``hasta`` son dias de Lima incluidos.
         */
        get: operations["consultar_auditoria_api_v1_admin_auditoria_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/auditoria/verificacion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Verificar Auditoria
         * @description INV-17. Recorre la cadena entera y la compara con las anclas (E09 §12).
         */
        get: operations["verificar_auditoria_api_v1_admin_auditoria_verificacion_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reclamos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Presentar
         * @description Publico o con sesion de cliente (el reclamo queda ligado a la cuenta). ``201 {numero,
         *     codigo_seguimiento, vence_en}``; la constancia llega por correo (y a la bandeja, con cuenta).
         */
        post: operations["presentar_api_v1_reclamos_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/reclamos/{numero}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Seguir
         * @description Sin el codigo correcto (o con un numero que no existe), ``NO_ENCONTRADO``. Sin datos del
         *     reclamante.
         */
        get: operations["seguir_api_v1_reclamos__numero__get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/yo/reclamos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Mios
         * @description Los reclamos presentados con esta cuenta, del mas nuevo al mas antiguo.
         */
        get: operations["mios_api_v1_yo_reclamos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reclamos": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Listar
         * @description ``{items: [reclamo_completo]}`` de su sede (supervisor) o de todas (finanzas), del mas nuevo
         *     al mas antiguo, hasta 500.
         */
        get: operations["listar_api_v1_admin_reclamos_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reclamos/{reclamo_id}/atencion": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Atender
         * @description ``registrado → en_atencion``; ``200 reclamo_completo``.
         */
        post: operations["atender_api_v1_admin_reclamos__reclamo_id__atencion_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/reclamos/{reclamo_id}/respuesta": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Responder
         * @description ``en_atencion → respondido``; ``200 reclamo_completo``. Envia el correo
         *     ``reclamo_respuesta``.
         */
        post: operations["responder_api_v1_admin_reclamos__reclamo_id__respuesta_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/pronosticos/funciones": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Funciones
         * @description ``{corrida, items: [{funcion_id, sede_id, pelicula_titulo, inicia_en, capacidad,
         *     entradas_esperadas, ocupacion_esperada}]}`` de la ultima corrida completada de esa semana.
         *     Sin ``sede_id``, la del usuario (gerencia: todas).
         */
        get: operations["funciones_api_v1_admin_pronosticos_funciones_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/pronosticos/dulceria": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dulceria
         * @description ``{corrida, items: [{sede_id, fecha, producto, unidades_esperadas}]}``, por producto y
         *     dia.
         */
        get: operations["dulceria_api_v1_admin_pronosticos_dulceria_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/pronosticos/corridas": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Corridas
         * @description ``{items: [corrida con metricas]}``, de la mas reciente a la mas antigua (hasta 100).
         */
        get: operations["corridas_api_v1_admin_pronosticos_corridas_get"];
        put?: never;
        /**
         * Pedir
         * @description ``202 {corrida}`` con la corrida ``pendiente``: la entrena el ``worker`` (duda 333).
         */
        post: operations["pedir_api_v1_admin_pronosticos_corridas_post"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parametros": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /** Listar */
        get: operations["listar_api_v1_admin_parametros_get"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/api/v1/admin/parametros/{clave}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /** Establecer */
        put: operations["establecer_api_v1_admin_parametros__clave__put"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /** AsientoPedido */
        AsientoPedido: {
            /** Fila */
            fila: string;
            /** Numero */
            numero: number;
            /** Columna */
            columna: number;
            /**
             * Tipo
             * @enum {string}
             */
            tipo: "regular" | "prime" | "silla_ruedas" | "acompanante";
            /** Pareja */
            pareja?: string | null;
        };
        /** CambioFuncion */
        CambioFuncion: {
            /** Pelicula Id */
            pelicula_id?: string | null;
            /** Sala Id */
            sala_id?: string | null;
            /** Inicia En */
            inicia_en?: string | null;
            /** Formato */
            formato?: ("2D" | "3D") | null;
            /** Idioma */
            idioma?: ("doblada" | "subtitulada") | null;
            /** Venta Desde */
            venta_desde?: string | null;
        };
        /** CambioPelicula */
        CambioPelicula: {
            /** Titulo */
            titulo?: string | null;
            /** Sinopsis */
            sinopsis?: string | null;
            /** Duracion Min */
            duracion_min?: number | null;
            /** Clasificacion */
            clasificacion?: ("APT" | "M14" | "M18") | null;
            /** Generos */
            generos?: string[] | null;
            /** Poster Url */
            poster_url?: string | null;
            /** Estreno En */
            estreno_en?: string | null;
            /** Popularidad Estimada */
            popularidad_estimada?: number | string | null;
            /** Activa */
            activa?: boolean | null;
        };
        /** CambioPreventa */
        CambioPreventa: {
            /** Pelicula Id */
            pelicula_id?: string | null;
            /** Nombre */
            nombre?: string | null;
            /** Inicia En */
            inicia_en?: string | null;
            /** Ritmo Admision Por Min */
            ritmo_admision_por_min?: number | null;
            /** Max Asientos Por Compra */
            max_asientos_por_compra?: number | null;
            /** Max Asientos Por Cuenta */
            max_asientos_por_cuenta?: number | null;
            /** Funcion Ids */
            funcion_ids?: string[] | null;
        };
        /** CambioSala */
        CambioSala: {
            /** Numero */
            numero?: number | null;
            /** Tipo */
            tipo?: ("regular" | "3d" | "prime") | null;
            /** Activa */
            activa?: boolean | null;
        };
        /** CambioSede */
        CambioSede: {
            /** Codigo */
            codigo?: string | null;
            /** Nombre */
            nombre?: string | null;
            /** Ciudad */
            ciudad?: string | null;
            /** Zona Precio */
            zona_precio?: ("lima" | "provincia") | null;
            /** Direccion */
            direccion?: string | null;
            /** Activa */
            activa?: boolean | null;
        };
        /** CambioTipoEntrada */
        CambioTipoEntrada: {
            /** Nombre */
            nombre: string;
            /** Descuento Pct */
            descuento_pct: number | string;
            /** Requiere Documento */
            requiere_documento: boolean;
            /** Documento Texto */
            documento_texto?: string | null;
            /** Activo */
            activo: boolean;
        };
        /** Consentimientos */
        Consentimientos: {
            /** Terminos */
            terminos: string;
            /** Privacidad */
            privacidad: string;
            /**
             * Marketing
             * @default false
             */
            marketing: boolean;
        };
        /** EstadoListo */
        EstadoListo: {
            /**
             * Estado
             * @enum {string}
             */
            estado: "ok" | "no_listo";
            /** Bd */
            bd: boolean;
            /** Redis */
            redis: boolean;
        };
        /** EstadoVivo */
        EstadoVivo: {
            /**
             * Estado
             * @constant
             */
            estado: "ok";
        };
        /** HTTPValidationError */
        HTTPValidationError: {
            /** Detail */
            detail?: components["schemas"]["ValidationError"][];
        };
        /** ItemCortesia */
        ItemCortesia: {
            /**
             * Funcion Id
             * Format: uuid
             */
            funcion_id: string;
            /** Asiento Ids */
            asiento_ids: string[];
        };
        /** PedidoAccesoPasskey */
        PedidoAccesoPasskey: {
            /** Id */
            id: string;
            /** Rawid */
            rawId: string;
            /**
             * Type
             * @constant
             */
            type: "public-key";
            /** Response */
            response: {
                [key: string]: unknown;
            };
            /** Clientextensionresults */
            clientExtensionResults?: {
                [key: string]: unknown;
            };
            /** Authenticatorattachment */
            authenticatorAttachment?: string | null;
        };
        /** PedidoApartado */
        PedidoApartado: {
            /**
             * Funcion Id
             * Format: uuid
             */
            funcion_id: string;
            /** Asiento Ids */
            asiento_ids: string[];
        };
        /** PedidoAprobacion */
        PedidoAprobacion: {
            /** Comentario */
            comentario?: string | null;
        };
        /** PedidoAsientos */
        PedidoAsientos: {
            /** Asientos */
            asientos: components["schemas"]["AsientoPedido"][];
        };
        /** PedidoBloqueo */
        PedidoBloqueo: {
            /** Asiento Ids */
            asiento_ids: string[];
            /** Motivo */
            motivo: string;
        };
        /**
         * PedidoBorrado
         * @description ``DELETE /yo``: el codigo de acceso pedido en los ultimos 10 min (E10 §2.3).
         */
        PedidoBorrado: {
            /** Codigo */
            codigo: string;
        };
        /** PedidoBorrador */
        PedidoBorrador: {
            /** Basada En Id */
            basada_en_id?: string | null;
            /**
             * Nota
             * @default
             */
            nota: string;
        };
        /** PedidoCambioCuenta */
        PedidoCambioCuenta: {
            /** Nombre */
            nombre?: string | null;
            /** Telefono */
            telefono?: string | null;
        };
        /**
         * PedidoCambioPersonal
         * @description Solo cambia lo que viene; ``sede_id: null`` explicito quita la sede.
         */
        PedidoCambioPersonal: {
            /** Rol */
            rol?: string | null;
            /** Sede Id */
            sede_id?: string | null;
            /** Activo */
            activo?: boolean | null;
        };
        /** PedidoCancelacion */
        PedidoCancelacion: {
            /** Motivo */
            motivo: string;
        };
        /** PedidoCierre */
        PedidoCierre: {
            /** Efectivo Contado */
            efectivo_contado: string;
            /** Motivo Diferencia */
            motivo_diferencia?: string | null;
        };
        /** PedidoCodigo */
        PedidoCodigo: {
            /** Correo */
            correo: string;
        };
        /** PedidoCompra */
        PedidoCompra: {
            /**
             * Apartado Id
             * Format: uuid
             */
            apartado_id: string;
            /** Items */
            items: components["schemas"]["PedidoItem"][];
            comprobante: components["schemas"]["kuntur__compras__esquemas__PedidoComprobante"];
            /** Correo Entrega */
            correo_entrega?: string | null;
        };
        /** PedidoCompraReventa */
        PedidoCompraReventa: {
            comprobante: components["schemas"]["kuntur__reventa__esquemas__PedidoComprobante"];
        };
        /** PedidoContrasena */
        PedidoContrasena: {
            /** Actual */
            actual: string;
            /** Nueva */
            nueva: string;
        };
        /**
         * PedidoCorrida
         * @description ``POST /admin/pronosticos/corridas {semana_inicio}``: el jueves de la semana de cine.
         */
        PedidoCorrida: {
            /**
             * Semana Inicio
             * Format: date
             */
            semana_inicio: string;
        };
        /** PedidoCortesia */
        PedidoCortesia: {
            /** Motivo */
            motivo: string;
            /** Destinatario Correo */
            destinatario_correo?: string | null;
            /** Items */
            items: components["schemas"]["ItemCortesia"][];
        };
        /** PedidoDesbloqueo */
        PedidoDesbloqueo: {
            /** Asiento Ids */
            asiento_ids: string[];
        };
        /** PedidoDispositivo */
        PedidoDispositivo: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Nombre */
            nombre: string;
        };
        /** PedidoEjecucion */
        PedidoEjecucion: {
            /**
             * Fecha
             * Format: date
             */
            fecha: string;
        };
        /**
         * PedidoEleccion
         * @description E07 §6: ``{eleccion: "reembolso"}`` o ``{eleccion: "cambio", funcion_destino_id,
         *     asiento_ids}``.
         */
        PedidoEleccion: {
            /**
             * Eleccion
             * @enum {string}
             */
            eleccion: "reembolso" | "cambio";
            /** Funcion Destino Id */
            funcion_destino_id?: string | null;
            /** Asiento Ids */
            asiento_ids?: string[] | null;
        };
        /** PedidoFuncion */
        PedidoFuncion: {
            /**
             * Pelicula Id
             * Format: uuid
             */
            pelicula_id: string;
            /**
             * Sala Id
             * Format: uuid
             */
            sala_id: string;
            /**
             * Inicia En
             * Format: date-time
             */
            inicia_en: string;
            /**
             * Formato
             * @enum {string}
             */
            formato: "2D" | "3D";
            /**
             * Idioma
             * @enum {string}
             */
            idioma: "doblada" | "subtitulada";
            /** Venta Desde */
            venta_desde?: string | null;
        };
        /** PedidoIngresoPersonal */
        PedidoIngresoPersonal: {
            /** Correo */
            correo: string;
            /** Contrasena */
            contrasena: string;
        };
        /** PedidoItem */
        PedidoItem: {
            /**
             * Asiento Id
             * Format: uuid
             */
            asiento_id: string;
            /** Tipo Entrada */
            tipo_entrada: string;
        };
        /** PedidoLatido */
        PedidoLatido: {
            /**
             * Dispositivo Id
             * Format: uuid
             */
            dispositivo_id: string;
            /** Pendientes */
            pendientes: number;
            /** Funciones Activas */
            funciones_activas: string[];
        };
        /** PedidoMarketing */
        PedidoMarketing: {
            /** Otorgado */
            otorgado: boolean;
        };
        /** PedidoNuevoPersonal */
        PedidoNuevoPersonal: {
            /** Correo */
            correo: string;
            /** Nombre */
            nombre: string;
            /** Rol */
            rol: string;
            /** Sede Id */
            sede_id?: string | null;
            /** Contrasena Inicial */
            contrasena_inicial: string;
        };
        /**
         * PedidoPago
         * @description E07 §6.3. ``monto_recibido`` es solo de efectivo en taquilla.
         */
        PedidoPago: {
            /**
             * Medio
             * @enum {string}
             */
            medio: "yape" | "tarjeta" | "efectivo";
            /** Token */
            token?: string | null;
            /** Monto Recibido */
            monto_recibido?: string | null;
        };
        /** PedidoPelicula */
        PedidoPelicula: {
            /** Titulo */
            titulo: string;
            /** Sinopsis */
            sinopsis: string;
            /** Duracion Min */
            duracion_min: number;
            /**
             * Clasificacion
             * @enum {string}
             */
            clasificacion: "APT" | "M14" | "M18";
            /** Generos */
            generos?: string[];
            /** Poster Url */
            poster_url: string;
            /**
             * Estreno En
             * Format: date
             */
            estreno_en: string;
            /**
             * Popularidad Estimada
             * @default 0.50
             */
            popularidad_estimada: number | string;
        };
        /** PedidoPreventa */
        PedidoPreventa: {
            /**
             * Pelicula Id
             * Format: uuid
             */
            pelicula_id: string;
            /** Nombre */
            nombre: string;
            /**
             * Inicia En
             * Format: date-time
             */
            inicia_en: string;
            /** Ritmo Admision Por Min */
            ritmo_admision_por_min: number;
            /** Max Asientos Por Compra */
            max_asientos_por_compra: number;
            /** Max Asientos Por Cuenta */
            max_asientos_por_cuenta: number;
            /** Funcion Ids */
            funcion_ids: string[];
        };
        /** PedidoPublicacion */
        PedidoPublicacion: {
            /**
             * Vigente Desde
             * Format: date-time
             */
            vigente_desde: string;
            /** Vigente Hasta */
            vigente_hasta?: string | null;
        };
        /** PedidoPublicar */
        PedidoPublicar: {
            /**
             * Entrada Id
             * Format: uuid
             */
            entrada_id: string;
            /** Precio */
            precio: string;
        };
        /** PedidoRechazo */
        PedidoRechazo: {
            /** Comentario */
            comentario: string;
        };
        /** PedidoReclamo */
        PedidoReclamo: {
            /**
             * Tipo
             * @enum {string}
             */
            tipo: "reclamo" | "queja";
            /**
             * Sede Id
             * Format: uuid
             */
            sede_id: string;
            /** Nombre */
            nombre: string;
            /**
             * Doc Tipo
             * @enum {string}
             */
            doc_tipo: "dni" | "ce" | "pasaporte" | "ruc";
            /** Doc Numero */
            doc_numero: string;
            /** Domicilio */
            domicilio: string;
            /** Telefono */
            telefono?: string | null;
            /** Correo */
            correo: string;
            /**
             * Es Menor
             * @default false
             */
            es_menor: boolean;
            /** Apoderado Nombre */
            apoderado_nombre?: string | null;
            /**
             * Bien Tipo
             * @enum {string}
             */
            bien_tipo: "producto" | "servicio";
            /** Monto Reclamado */
            monto_reclamado?: string | null;
            /** Descripcion */
            descripcion: string;
            /** Pedido */
            pedido: string;
            /** Codigo Compra */
            codigo_compra?: string | null;
        };
        /** PedidoReembolsoManual */
        PedidoReembolsoManual: {
            /**
             * Compra Id
             * Format: uuid
             */
            compra_id: string;
            /** Entrada Ids */
            entrada_ids?: string[] | null;
            /** Monto */
            monto?: string | null;
            /** Motivo Texto */
            motivo_texto?: string | null;
        };
        /** PedidoRegistro */
        PedidoRegistro: {
            /** Token Registro */
            token_registro: string;
            /** Nombre */
            nombre: string;
            /**
             * Declara Mayor Edad
             * @constant
             */
            declara_mayor_edad: true;
            consentimientos: components["schemas"]["Consentimientos"];
        };
        /** PedidoRegistroPasskey */
        PedidoRegistroPasskey: {
            /** Id */
            id: string;
            /** Rawid */
            rawId: string;
            /**
             * Type
             * @constant
             */
            type: "public-key";
            /** Response */
            response: {
                [key: string]: unknown;
            };
            /** Clientextensionresults */
            clientExtensionResults?: {
                [key: string]: unknown;
            };
            /** Authenticatorattachment */
            authenticatorAttachment?: string | null;
            /** Nombre */
            nombre: string;
        };
        /** PedidoReprogramacion */
        PedidoReprogramacion: {
            /**
             * Inicia En
             * Format: date-time
             */
            inicia_en: string;
            /** Sala Id */
            sala_id?: string | null;
            /** Motivo */
            motivo: string;
        };
        /** PedidoResolucion */
        PedidoResolucion: {
            /** Resolucion */
            resolucion: string;
        };
        /** PedidoRespuesta */
        PedidoRespuesta: {
            /** Respuesta */
            respuesta: string;
        };
        /** PedidoRitmo */
        PedidoRitmo: {
            /** Ritmo Admision Por Min */
            ritmo_admision_por_min: number;
        };
        /** PedidoSala */
        PedidoSala: {
            /**
             * Sede Id
             * Format: uuid
             */
            sede_id: string;
            /** Numero */
            numero: number;
            /**
             * Tipo
             * @enum {string}
             */
            tipo: "regular" | "3d" | "prime";
        };
        /** PedidoSede */
        PedidoSede: {
            /** Codigo */
            codigo: string;
            /** Nombre */
            nombre: string;
            /** Ciudad */
            ciudad: string;
            /**
             * Zona Precio
             * @enum {string}
             */
            zona_precio: "lima" | "provincia";
            /** Direccion */
            direccion: string;
            /** Activa */
            activa?: boolean | null;
        };
        /** PedidoSesion */
        PedidoSesion: {
            /** Correo */
            correo: string;
            /** Codigo */
            codigo: string;
        };
        /** PedidoSimulacion */
        PedidoSimulacion: {
            /**
             * Semana Inicio
             * Format: date
             */
            semana_inicio: string;
        };
        /** PedidoSincronizacion */
        PedidoSincronizacion: {
            /**
             * Dispositivo Id
             * Format: uuid
             */
            dispositivo_id: string;
            /** Validaciones */
            validaciones: components["schemas"]["ValidacionHecha"][];
        };
        /** PedidoSugerencia */
        PedidoSugerencia: {
            /** Cantidad */
            cantidad: number;
            /**
             * Preferencia
             * @enum {string}
             */
            preferencia: "centro" | "pasillo";
            /** Presupuesto */
            presupuesto?: string | null;
        };
        /** PedidoTipoEntrada */
        PedidoTipoEntrada: {
            /** Codigo */
            codigo: string;
            /** Abreviatura */
            abreviatura: string;
            /** Nombre */
            nombre: string;
            /** Descuento Pct */
            descuento_pct: number | string;
            /** Documento Texto */
            documento_texto?: string | null;
        };
        /** PedidoTotp */
        PedidoTotp: {
            /** Codigo */
            codigo: string;
        };
        /** PedidoTurno */
        PedidoTurno: {
            /** Fondo Inicial */
            fondo_inicial: string;
        };
        /** PedidoVacio */
        PedidoVacio: Record<string, never>;
        /** PedidoValidacion */
        PedidoValidacion: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Dispositivo Id
             * Format: uuid
             */
            dispositivo_id: string;
            /**
             * Tipo
             * @enum {string}
             */
            tipo: "ingreso" | "salida" | "reingreso";
            /** Token Qr */
            token_qr: string;
            /** Funciones Activas */
            funciones_activas: string[];
            /**
             * Ocurrida En
             * Format: date-time
             */
            ocurrida_en: string;
            /** Hlc */
            hlc: string;
        };
        /** PedidoValor */
        PedidoValor: {
            /** Valor */
            valor: unknown;
        };
        /** PrecioBaseEntrada */
        PrecioBaseEntrada: {
            /**
             * Sede Id
             * Format: uuid
             */
            sede_id: string;
            /**
             * Formato
             * @enum {string}
             */
            formato: "2D" | "3D";
            /**
             * Clase Precio
             * @enum {string}
             */
            clase_precio: "regular" | "prime";
            /** Monto */
            monto: string;
            /** Piso */
            piso: string;
            /** Techo */
            techo: string;
        };
        /** ReglaEntrada */
        ReglaEntrada: {
            /** Id */
            id?: string | null;
            /** Nombre */
            nombre: string;
            /** Prioridad */
            prioridad: number;
            /** Ajuste Pct */
            ajuste_pct: number | string;
            /**
             * Activa
             * @default true
             */
            activa: boolean;
            /** Condiciones */
            condiciones?: {
                [key: string]: unknown;
            };
        };
        /**
         * ValidacionHecha
         * @description E07 §8.3. Una aceptada trae su entrada y no trae motivo; una rechazada trae un motivo de
         *     E02 §11 (con QR ilegible o falso, sin entrada).
         */
        ValidacionHecha: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Tipo
             * @enum {string}
             */
            tipo: "ingreso" | "salida" | "reingreso";
            /** Entrada Id */
            entrada_id?: string | null;
            /** Funcion Id */
            funcion_id?: string | null;
            /**
             * Resultado
             * @enum {string}
             */
            resultado: "aceptada" | "rechazada";
            /** Motivo Rechazo */
            motivo_rechazo?: string | null;
            /**
             * Ocurrida En
             * Format: date-time
             */
            ocurrida_en: string;
            /** Hlc */
            hlc: string;
        };
        /** ValidationError */
        ValidationError: {
            /** Location */
            loc: (string | number)[];
            /** Message */
            msg: string;
            /** Error Type */
            type: string;
            /** Input */
            input?: unknown;
            /** Context */
            ctx?: Record<string, never>;
        };
        /**
         * VersionEntrada
         * @description ``PUT`` con la version completa (E07 §13.1). Los campos de solo lectura que trae el
         *     ``GET`` se aceptan y se ignoran (duda 11 de la verificadora).
         */
        VersionEntrada: {
            /** Id */
            id?: string | null;
            /** Numero */
            numero?: number | null;
            /** Estado */
            estado?: string | null;
            /** Vigente Desde */
            vigente_desde?: unknown;
            /** Vigente Hasta */
            vigente_hasta?: unknown;
            /** Basada En Id */
            basada_en_id?: string | null;
            /** Creado En */
            creado_en?: unknown;
            /**
             * Nota
             * @default
             */
            nota: string;
            /** Tope Descuento Pct */
            tope_descuento_pct: number | string;
            /** Precios Base */
            precios_base: components["schemas"]["PrecioBaseEntrada"][];
            /** Reglas */
            reglas?: components["schemas"]["ReglaEntrada"][];
        };
        /**
         * PedidoComprobante
         * @description E07 §6.2. La forma de cada tipo (boleta con DNI opcional, factura con RUC y razon social)
         *     la valida ``dominio.comprobante``.
         */
        kuntur__compras__esquemas__PedidoComprobante: {
            /** Tipo */
            tipo: string;
            /** Dni */
            dni?: string | null;
            /** Ruc */
            ruc?: string | null;
            /** Razon Social */
            razon_social?: string | null;
        };
        /**
         * PedidoComprobante
         * @description Como el de ``POST /compras`` (E07 §6.2); la forma de cada tipo la valida ``compras``.
         */
        kuntur__reventa__esquemas__PedidoComprobante: {
            /** Tipo */
            tipo: string;
            /** Dni */
            dni?: string | null;
            /** Ruc */
            ruc?: string | null;
            /** Razon Social */
            razon_social?: string | null;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    vivo_api_v1_salud_vivo_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EstadoVivo"];
                };
            };
        };
    };
    listo_api_v1_salud_listo_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EstadoListo"];
                };
            };
            /** @description Alguna dependencia no responde */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EstadoListo"];
                };
            };
        };
    };
    eventos_api_v1_eventos_get: {
        parameters: {
            query: {
                canal: string[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/event-stream": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pedir_codigo_api_v1_autenticacion_codigos_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCodigo"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ingresar_api_v1_autenticacion_sesiones_post: {
        parameters: {
            query?: never;
            header?: {
                "User-Agent"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSesion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    registrar_api_v1_cuentas_post: {
        parameters: {
            query?: never;
            header?: {
                "User-Agent"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoRegistro"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    opciones_registro_passkey_api_v1_autenticacion_passkeys_registro_opciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PedidoVacio"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    registrar_passkey_api_v1_autenticacion_passkeys_registro_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoRegistroPasskey"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    opciones_acceso_passkey_api_v1_autenticacion_passkeys_acceso_opciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PedidoVacio"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    acceder_con_passkey_api_v1_autenticacion_passkeys_acceso_post: {
        parameters: {
            query?: never;
            header?: {
                "User-Agent"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoAccesoPasskey"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_passkeys_api_v1_yo_passkeys_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    borrar_passkey_api_v1_yo_passkeys__passkey_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                passkey_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    salir_api_v1_autenticacion_sesiones_actual_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
        };
    };
    yo_api_v1_yo_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    borrar_cuenta_api_v1_yo_delete: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoBorrado"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cambiar_yo_api_v1_yo_patch: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCambioCuenta"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_sesiones_api_v1_yo_sesiones_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    cerrar_otra_api_v1_yo_sesiones__sesion_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sesion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_consentimientos_api_v1_yo_consentimientos_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    cambiar_marketing_api_v1_yo_consentimientos_marketing_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoMarketing"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_datos_api_v1_yo_datos_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
        };
    };
    documento_legal_api_v1_documentos_legales__tipo__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                tipo: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ingresar_personal_api_v1_autenticacion_personal_sesiones_post: {
        parameters: {
            query?: never;
            header?: {
                "User-Agent"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoIngresoPersonal"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    enrolar_totp_api_v1_autenticacion_personal_totp_enrolamiento_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
        };
    };
    verificar_totp_api_v1_autenticacion_personal_totp_verificacion_post: {
        parameters: {
            query?: never;
            header?: {
                "User-Agent"?: string | null;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoTotp"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cambiar_contrasena_api_v1_yo_contrasena_put: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoContrasena"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_personal_api_v1_admin_personal_get: {
        parameters: {
            query?: {
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    crear_personal_api_v1_admin_personal_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoNuevoPersonal"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_personal_api_v1_admin_personal__cuenta_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cuenta_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCambioPersonal"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    restablecer_mfa_api_v1_admin_personal__cuenta_id__restablecimiento_mfa_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                cuenta_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_sedes_api_v1_admin_sedes_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    crear_sede_api_v1_admin_sedes_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSede"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_sede_api_v1_admin_sedes__sede_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sede_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioSede"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_peliculas_api_v1_admin_peliculas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    crear_pelicula_api_v1_admin_peliculas_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoPelicula"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_pelicula_api_v1_admin_peliculas__pelicula_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pelicula_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioPelicula"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_salas_api_v1_admin_salas_get: {
        parameters: {
            query?: {
                sede_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    crear_sala_api_v1_admin_salas_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSala"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_sala_api_v1_admin_salas__sala_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sala_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioSala"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reemplazar_asientos_api_v1_admin_salas__sala_id__asientos_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sala_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoAsientos"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_funciones_api_v1_admin_funciones_get: {
        parameters: {
            query?: {
                sede_id?: string | null;
                fecha?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    crear_funcion_api_v1_admin_funciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoFuncion"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_funcion_api_v1_admin_funciones__funcion_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioFuncion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancelar_funcion_api_v1_admin_funciones__funcion_id__cancelacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCancelacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reprogramar_funcion_api_v1_admin_funciones__funcion_id__reprogramacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoReprogramacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sedes_api_v1_sedes_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    cartelera_api_v1_cartelera_get: {
        parameters: {
            query: {
                sede_id: string;
                fecha?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    peliculas_api_v1_peliculas_get: {
        parameters: {
            query?: {
                q?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ficha_api_v1_peliculas__pelicula_id__get: {
        parameters: {
            query?: {
                sede_id?: string | null;
                fecha?: string | null;
            };
            header?: never;
            path: {
                pelicula_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    funciones_api_v1_funciones_get: {
        parameters: {
            query?: {
                q?: string | null;
                pelicula_id?: string | null;
                sede_id?: string | null;
                fecha?: string | null;
                hora_desde?: string | null;
                hora_hasta?: string | null;
                formato?: ("2D" | "3D") | null;
                idioma?: ("doblada" | "subtitulada") | null;
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    detalle_api_v1_funciones__funcion_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mapa_api_v1_funciones__funcion_id__mapa_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sugerencias_api_v1_funciones__funcion_id__sugerencias_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSugerencia"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_tipos_api_v1_admin_tipos_entrada_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    crear_tipo_api_v1_admin_tipos_entrada_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoTipoEntrada"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_tipo_api_v1_admin_tipos_entrada__codigo__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                codigo: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioTipoEntrada"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_versiones_api_v1_admin_versiones_precios_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    crear_borrador_api_v1_admin_versiones_precios_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoBorrador"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    obtener_version_api_v1_admin_versiones_precios__version_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                version_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    guardar_version_api_v1_admin_versiones_precios__version_id__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                version_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VersionEntrada"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    simular_api_v1_admin_versiones_precios__version_id__simulacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                version_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSimulacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publicar_api_v1_admin_versiones_precios__version_id__publicacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                version_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoPublicacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description REQUIERE_APROBACION: queda pendiente de otro gerente */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    apartar_api_v1_apartados_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoApartado"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    obtener_api_v1_apartados__apartado_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                apartado_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancelar_api_v1_apartados__apartado_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                apartado_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    crear_compra_api_v1_compras_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCompra"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ver_compra_api_v1_compras__compra_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                compra_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pagar_api_v1_compras__compra_id__pagos_post: {
        parameters: {
            query?: never;
            header: {
                "idempotency-key": string;
            };
            path: {
                compra_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoPago"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cancelar_compra_api_v1_compras__compra_id__cancelacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                compra_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_compras_api_v1_yo_compras_get: {
        parameters: {
            query?: {
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mis_opciones_api_v1_yo_opciones_cancelacion_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    elegir_opcion_api_v1_opciones_cancelacion__opcion_id__eleccion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                opcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoEleccion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    buscar_en_taquilla_api_v1_taquilla_compras_get: {
        parameters: {
            query: {
                codigo: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pagar_reembolso_en_efectivo_api_v1_taquilla_reembolsos__reembolso_id__pago_en_efectivo_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                reembolso_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    regularizar_api_v1_taquilla_entradas__entrada_id__regularizacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entrada_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reembolso_manual_api_v1_admin_reembolsos_manuales_post: {
        parameters: {
            query?: never;
            header: {
                "idempotency-key": string;
            };
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoReembolsoManual"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    abrir_api_v1_taquilla_turnos_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoTurno"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    actual_api_v1_taquilla_turnos_actual_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    cerrar_api_v1_taquilla_turnos_actual_cierre_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCierre"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    registrar_dispositivo_api_v1_ingreso_dispositivos_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoDispositivo"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    funciones_api_v1_ingreso_funciones_get: {
        parameters: {
            query: {
                sede_id: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    manifiesto_api_v1_ingreso_manifiesto_get: {
        parameters: {
            query: {
                funcion_id: string[];
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    validar_api_v1_ingreso_validaciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoValidacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    sincronizar_api_v1_ingreso_sincronizaciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoSincronizacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    latido_api_v1_ingreso_latidos_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoLatido"];
            };
        };
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    aforo_api_v1_sedes__sede_id__aforo_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sede_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    lectores_api_v1_sedes__sede_id__lectores_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                sede_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    pedir_turno_api_v1_filas__ambito__turnos_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ambito: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mi_turno_api_v1_filas__ambito__turnos_mio_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ambito: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dejar_turno_api_v1_filas__ambito__turnos_mio_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ambito: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    estado_fila_api_v1_filas__ambito__estado_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                ambito: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_preventas_api_v1_admin_preventas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    crear_preventa_api_v1_admin_preventas_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoPreventa"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    modificar_preventa_api_v1_admin_preventas__preventa_id__patch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                preventa_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CambioPreventa"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cambiar_ritmo_api_v1_admin_preventas__preventa_id__ritmo_put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                preventa_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoRitmo"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    cerrar_preventa_api_v1_admin_preventas__preventa_id__cierre_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                preventa_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    llaves_publicas_api_v1_entradas_llaves_publicas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    mis_entradas_api_v1_yo_entradas_get: {
        parameters: {
            query?: {
                estado?: ("vigente" | "en_reventa" | "usada" | "anulada" | "vencida") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    entrada_api_v1_entradas__entrada_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                entrada_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    de_compra_api_v1_compras__compra_id__comprobantes_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                compra_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ver_api_v1_comprobantes__comprobante_id__get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                comprobante_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ver_pdf_api_v1_comprobantes__comprobante_id__pdf_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                comprobante_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/pdf": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bandeja_api_v1_yo_notificaciones_get: {
        parameters: {
            query?: {
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    leer_api_v1_yo_notificaciones__notificacion_id__lectura_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                notificacion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_api_v1_admin_aprobaciones_get: {
        parameters: {
            query?: {
                estado?: ("pendiente" | "aprobada" | "rechazada" | "cancelada") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    aprobar_api_v1_admin_aprobaciones__solicitud_id__aprobacion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                solicitud_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoAprobacion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    rechazar_api_v1_admin_aprobaciones__solicitud_id__rechazo_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                solicitud_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoRechazo"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    aviso_pasarela_api_v1_webhooks_pasarela__pasarela__post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                pasarela: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    diferencias_api_v1_admin_conciliacion_diferencias_get: {
        parameters: {
            query?: {
                estado?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    ejecutar_conciliacion_api_v1_admin_conciliacion_ejecuciones_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoEjecucion"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    resolver_diferencia_api_v1_admin_conciliacion_diferencias__diferencia_id__resolucion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                diferencia_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoResolucion"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reembolsos_api_v1_admin_reembolsos_get: {
        parameters: {
            query?: {
                estado?: string | null;
                desde?: string | null;
                hasta?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    publicar_api_v1_reventas_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoPublicar"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    retirar_api_v1_reventas__oferta_id__delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                oferta_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mias_api_v1_yo_reventas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    de_funcion_api_v1_funciones__funcion_id__reventas_get: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    comprar_api_v1_reventas__oferta_id__compras_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                oferta_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCompraReventa"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    bloquear_api_v1_admin_funciones__funcion_id__bloqueos_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoBloqueo"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    desbloquear_api_v1_admin_funciones__funcion_id__bloqueos_delete: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                funcion_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoDesbloqueo"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_api_v1_admin_cortesias_get: {
        parameters: {
            query?: {
                funcion_id?: string | null;
                desde?: string | null;
                hasta?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    emitir_api_v1_admin_cortesias_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCortesia"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description REQUIERE_APROBACION: la operacion supera el umbral */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_api_v1_admin_alertas_antifraude_get: {
        parameters: {
            query?: {
                estado?: ("abierta" | "revisada") | null;
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    revisar_api_v1_admin_alertas_antifraude__alerta_id__revision_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                alerta_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    reporte_csv_api_v1_admin_reportes__tipo__csv_get: {
        parameters: {
            query?: {
                desde?: string | null;
                hasta?: string | null;
                sede_id?: string | null;
            };
            header?: never;
            path: {
                tipo: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "text/csv": unknown;
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    panel_api_v1_admin_panel_get: {
        parameters: {
            query?: {
                desde?: string | null;
                hasta?: string | null;
                sede_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    consultar_auditoria_api_v1_admin_auditoria_get: {
        parameters: {
            query?: {
                entidad?: string | null;
                accion?: string | null;
                actor_id?: string | null;
                desde?: string | null;
                hasta?: string | null;
                limite?: number;
                cursor?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    verificar_auditoria_api_v1_admin_auditoria_verificacion_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    presentar_api_v1_reclamos_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoReclamo"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    seguir_api_v1_reclamos__numero__get: {
        parameters: {
            query?: {
                codigo_seguimiento?: string | null;
            };
            header?: never;
            path: {
                numero: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    mios_api_v1_yo_reclamos_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    listar_api_v1_admin_reclamos_get: {
        parameters: {
            query?: {
                estado?: ("registrado" | "en_atencion" | "respondido") | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    atender_api_v1_admin_reclamos__reclamo_id__atencion_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                reclamo_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    responder_api_v1_admin_reclamos__reclamo_id__respuesta_post: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                reclamo_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoRespuesta"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    funciones_api_v1_admin_pronosticos_funciones_get: {
        parameters: {
            query: {
                semana_inicio: string;
                sede_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    dulceria_api_v1_admin_pronosticos_dulceria_get: {
        parameters: {
            query: {
                semana_inicio: string;
                sede_id?: string | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    corridas_api_v1_admin_pronosticos_corridas_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    pedir_api_v1_admin_pronosticos_corridas_post: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoCorrida"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
    listar_api_v1_admin_parametros_get: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
        };
    };
    establecer_api_v1_admin_parametros__clave__put: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                clave: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PedidoValor"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: unknown;
                    };
                };
            };
            /** @description Validation Error */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HTTPValidationError"];
                };
            };
        };
    };
}
