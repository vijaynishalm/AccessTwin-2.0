\getenv keycloak_password KEYCLOAK_DB_PASSWORD
\getenv accesstwin_password ACCESSTWIN_DB_PASSWORD

CREATE ROLE keycloak_app
    WITH LOGIN PASSWORD :'keycloak_password';

CREATE ROLE accesstwin_app
    WITH LOGIN PASSWORD :'accesstwin_password';

CREATE DATABASE keycloak
    OWNER keycloak_app;

CREATE DATABASE accesstwin
    OWNER accesstwin_app;

REVOKE CONNECT ON DATABASE keycloak FROM PUBLIC;

REVOKE CONNECT ON DATABASE accesstwin FROM PUBLIC;

GRANT CONNECT ON DATABASE keycloak TO keycloak_app;

GRANT CONNECT ON DATABASE accesstwin TO accesstwin_app;