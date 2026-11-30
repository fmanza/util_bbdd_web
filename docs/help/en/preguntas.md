# Frequently asked questions

**I cannot create a connection: “target not allowed”.** The server is not in *Allowed targets*; ask an administrator.

**I do not see “Launch run”.** You need to be an editor or owner of the project.

**It does not let me dump or apply.** You need to be the owner, have the permission (*Write data* or *Apply DDL*), a
preview or dry run from the last hour and a target connection that is not read-only.

**The run “Exceeded the maximum time”.** Narrow the scope (one table, a filter) or ask the administrator to raise that
operation's limit. The generated files are kept.

**“The preview has changed”.** Something changed between the preview and the write (structure, rows, file): launch
another preview.

**Where is the Word or Excel file?** In its format's section (documentation) or in *Reports* (comparison), not in
*Artefacts*.

**An error shows a “Reference”.** Give it to the administrator: with it they find the request in the logs.

**“Too many requests”.** Wait the seconds the message says.
