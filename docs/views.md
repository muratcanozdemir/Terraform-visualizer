# Exploring the map

Modules are drawn as single boxes. Click one to open it; use the path above the drawing to
go back up.

| Button | Shows |
|---|---|
| Flow | Layers, in dependency order |
| Graph | A force-directed layout |
| Matrix | Which item depends on which |
| All edges | Also the dependencies already implied by a longer path (Flow and Graph) |
| Changes only | Only what differs, when comparing or viewing a plan |
| Export SVG / PNG | The current drawing |

## A single resource

Click a resource to see how much is upstream and downstream of it, its changed attributes,
risk flags and blast radius: everything that depends on it, by module.

![A selected resource with its side panel](images/resource.png)

**Find a resource** jumps to any resource and its direct neighbours.

## Large levels

A level with more than 300 nodes is grouped by resource type.
