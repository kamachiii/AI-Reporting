"""Trusted, schema-bound metadata SQL. Never used to run AI-generated SQL.

sys.columns retains original names/ordinal positions and byte-based lengths;
normalize to the existing information_schema snapshot contract in SQL.
"""

COLUMNS_SQL = """SELECT o.name AS table_name,c.name AS column_name,
    COALESCE(bt.name,ut.name) AS data_type,ut.name AS native_type,
    CASE WHEN c.is_nullable=1 THEN 'YES' ELSE 'NO' END AS is_nullable,
    CASE WHEN c.default_object_id=0 THEN NULL ELSE COALESCE(d.definition,OBJECT_DEFINITION(c.default_object_id)) END AS column_default,
    c.column_id AS ordinal_position,
    CASE WHEN COALESCE(bt.name,ut.name) IN ('tinyint','smallint','int','bigint','decimal','numeric','real','float','money','smallmoney') THEN c.precision END AS numeric_precision,
    CASE WHEN COALESCE(bt.name,ut.name) IN ('tinyint','smallint','int','bigint','decimal','numeric','money','smallmoney') THEN c.scale END AS numeric_scale,
    CASE WHEN COALESCE(bt.name,ut.name)='ntext' THEN 1073741823
         WHEN COALESCE(bt.name,ut.name) IN ('text','image') THEN 2147483647
         WHEN COALESCE(bt.name,ut.name) IN ('nchar','nvarchar') AND c.max_length<>-1 THEN c.max_length/2
         WHEN COALESCE(bt.name,ut.name) IN ('char','varchar','nchar','nvarchar','binary','varbinary') THEN c.max_length END AS character_maximum_length,
    CASE WHEN COALESCE(bt.name,ut.name)='datetime' THEN 3
         WHEN COALESCE(bt.name,ut.name) IN ('smalldatetime','date') THEN 0
         WHEN COALESCE(bt.name,ut.name) IN ('datetime2','time','datetimeoffset') THEN c.scale END AS datetime_precision
    FROM sys.objects o JOIN sys.schemas s ON s.schema_id=o.schema_id
    JOIN sys.columns c ON c.object_id=o.object_id
    JOIN sys.types ut ON ut.user_type_id=c.user_type_id
    LEFT JOIN sys.types bt ON bt.user_type_id=c.system_type_id AND bt.user_type_id=bt.system_type_id
    LEFT JOIN sys.default_constraints d ON d.object_id=c.default_object_id
    WHERE s.name=? AND DB_NAME()=? AND o.type IN ('U','V')
    ORDER BY o.name,c.column_id"""

KINDS_SQL = """SELECT o.name AS table_name,
    CASE WHEN o.type='U' THEN 'BASE TABLE' ELSE 'VIEW' END AS table_type
    FROM sys.objects o JOIN sys.schemas s ON s.schema_id=o.schema_id
    WHERE s.name=? AND DB_NAME()=? AND o.type IN ('U','V') ORDER BY o.name"""

KEYS_SQL = """SELECT t.name AS table_name,k.name AS constraint_name,
    CASE WHEN k.type='PK' THEN 'PRIMARY KEY' ELSE 'UNIQUE' END AS constraint_type,
    c.name AS column_name,ic.key_ordinal AS ordinal_position
    FROM sys.key_constraints k JOIN sys.tables t ON t.object_id=k.parent_object_id
    JOIN sys.schemas s ON s.schema_id=t.schema_id
    JOIN sys.index_columns ic ON ic.object_id=t.object_id AND ic.index_id=k.unique_index_id
    JOIN sys.columns c ON c.object_id=t.object_id AND c.column_id=ic.column_id
    WHERE s.name=? AND ic.key_ordinal>0
    ORDER BY t.name,k.name,ic.key_ordinal"""
