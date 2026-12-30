# Mission reference

Use doctor for current schema. A mission has tasks and optional workers, adaptive, cache, stop_after and memory_mb. Use unique task IDs and explicit deps. Output maps field names to primitive Python type names. equals checks required values. Locks are shared names within the mission. Absolute deadline is Unix seconds. ram is reserved MiB. A larger priority runs earlier. Use read effects only.

|Type|Input|Output|
|---|---|---|
|delay|seconds and value|value|
|cpu|n up to 5000000|value, integer square root sum|
|count|none|count of parents|
|document|file alias|words|
|json|file alias|keys, first 100|
|csv or xlsx|file alias|rows excluding header and columns|
|fetch|source alias|text|
|sort, dedup, normalize, batch, filter|items or parent values, filter also needs min|items|
|lookup|kind|historical seconds|

Supply files or URLs only via trusted configuration. A parent's value is used automatically by collection tasks. Otherwise the complete parent data object is used. Example input for a task reading a configured file is `{"id":"x","type":"document","input":{"file":"paper"},"output":{"words":"int"}}`.
