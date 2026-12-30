# `Properties`

`doc.properties` returns a `Properties` snapshot of editable metadata with
explicit-edit semantics: setters record pending edits and nothing is sent until
`apply()` or a save. `CustomProperties` is the case-insensitive custom property
mapping; `CustomProperty` is the full record with stored kind and bookmark link.

```python
from wordcraft import Document

with Document.open("paper.docx") as doc:
    props = doc.properties
    props.title = "A Title"
    props.custom.set("Project", "New value", link_target="Bookmark1")
    props.apply()
```

See the [Metadata guide](../guide/metadata.md) for field tables, preservation rules,
date formats and custom property details.

::: wordcraft.Properties
    options:
      members:
        - pending
        - is_dirty
        - apply
        - reload
        - snapshot
        - app
        - title
        - subject
        - author
        - keywords
        - comments
        - category
        - status
        - last_modified_by
        - revision
        - created
        - modified
        - last_printed
        - template
        - manager
        - company
        - hyperlink_base

::: wordcraft.CustomProperties
    options:
      members:
        - set
        - get_property
        - properties

::: wordcraft.CustomProperty
