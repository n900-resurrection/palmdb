# palmdb: Palm OS applications from palmdb.net for PumpkinOS (palmget in the terminal, palmdb-hildon in a window). Conventions: ../../mk/app.mk
override APP := palmdb
VERSION ?= 0.1.0
REV     ?= 1maemo3
DEPS    := hildonlite
RUN_CMD := /usr/bin/palmget categories
ICON_OUT := icons/64.png
include ../../mk/app.mk
