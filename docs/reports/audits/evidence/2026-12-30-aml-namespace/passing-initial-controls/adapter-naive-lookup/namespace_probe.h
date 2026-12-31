/* Host-only observation in one single-threaded, permanent namespace after the
 * initial _PRT evaluation. All subsequent reads inspect static objects: no AML
 * method is invoked, so the namespace cannot change between these observations.
 * Node pointers remain private to this owner and are cleared before reset.
 * Copied paths/indices describe this snapshot, not native authority/generations.
 */
#define NAMESPACE_NODES 64u
#define NAMESPACE_LINKS 32u
#define NAMESPACE_ROUTES 128u
#define NAMESPACE_DEPTH 8u
#define NAMESPACE_PATH 64u
#define NAMESPACE_STEPS 512u

struct copied_text { size_t offset, length; };
struct namespace_node {
    uacpi_namespace_node *node;
    struct copied_text path;
    size_t parent;
    uint32_t status;
    unsigned depth;
    int device, status_default;
};
struct namespace_link { size_t node, hid, crs; };
struct namespace_snapshot {
    struct namespace_node nodes[NAMESPACE_NODES];
    struct namespace_link links[NAMESPACE_LINKS];
    size_t row_links[NAMESPACE_ROUTES];
    struct copied_text query;
    size_t node_count, link_count, row_count, scope, hid, crs, steps;
};

static uacpi_status namespace_tick(struct namespace_snapshot *graph)
{
    if (owner.failure) return UACPI_STATUS_DENIED;
    if (graph->steps == NAMESPACE_STEPS) return deny("namespace-limit");
    if (monotonic_ns() >= owner.deadline_ns) return deny("deadline");
    graph->steps++;
    return UACPI_STATUS_OK;
}

static uacpi_status namespace_path(uacpi_namespace_node *node,
                                    struct result_snapshot *snapshot,
                                    struct copied_text *out)
{
    const char *path = uacpi_namespace_node_generate_absolute_path(node);
    if (!path) return UACPI_STATUS_OUT_OF_MEMORY;
    size_t length = strnlen(path, NAMESPACE_PATH);
    if (length == NAMESPACE_PATH || length + 1 > RESULT_BYTES - snapshot->used) {
        uacpi_free_absolute_path(path);
        return deny("namespace-limit");
    }
    out->offset = snapshot->used;
    out->length = length + 1;
    memcpy(snapshot->bytes + snapshot->used, path, length + 1);
    snapshot->used += length + 1;
    uacpi_free_absolute_path(path);
    return UACPI_STATUS_OK;
}

/* A missing optional member is different from any failure or method. The
 * acquired object reference is consumed by the immediate caller below. */
static uacpi_status namespace_static(uacpi_namespace_node *node, const char *name,
                                      int optional, uacpi_object **out)
{
    uacpi_namespace_node *member = NULL;
    *out = NULL;
    uacpi_status status = uacpi_namespace_node_find(node, name, &member);
    if (status == UACPI_STATUS_NOT_FOUND && optional) return UACPI_STATUS_OK;
    if (status != UACPI_STATUS_OK) return status;
    if (uacpi_namespace_node_parent(member) != node || uacpi_namespace_node_is_alias(member))
        return deny("namespace-alias");
    status = uacpi_namespace_node_acquire_object(member, out);
    if (status != UACPI_STATUS_OK) return status;
    if (uacpi_object_get_type(*out) == UACPI_OBJECT_METHOD) {
        uacpi_object_unref(*out);
        *out = NULL;
        return deny("namespace-method");
    }
    return UACPI_STATUS_OK;
}

static uacpi_status namespace_node(uacpi_namespace_node *node, unsigned depth,
                                    struct result_snapshot *snapshot,
                                    struct namespace_snapshot *graph, size_t *out)
{
    uacpi_status status = namespace_tick(graph);
    if (status != UACPI_STATUS_OK) return status;
    for (size_t i = 0; i < graph->node_count; i++) {
        if (graph->nodes[i].node == node) { *out = i; return UACPI_STATUS_OK; }
    }
    if (!node || depth > NAMESPACE_DEPTH || graph->node_count == NAMESPACE_NODES)
        return deny("namespace-limit");
    if (uacpi_namespace_node_is_alias(node)) return deny("namespace-alias");
    uacpi_object_type type;
    status = uacpi_namespace_node_type(node, &type);
    if (status != UACPI_STATUS_OK) return status;
    if (type != UACPI_OBJECT_DEVICE && type != UACPI_OBJECT_UNINITIALIZED)
        return deny("namespace-type");
    size_t parent_index = SIZE_MAX;
    uacpi_namespace_node *parent = uacpi_namespace_node_parent(node);
    if (parent && parent != uacpi_namespace_root()) {
        status = namespace_node(parent, depth + 1, snapshot, graph, &parent_index);
        if (status != UACPI_STATUS_OK) return status;
    }
    if (graph->node_count == NAMESPACE_NODES) return deny("namespace-limit");
    struct namespace_node *record = &graph->nodes[graph->node_count];
    record->node = node;
    record->parent = parent_index;
    record->depth = parent_index == SIZE_MAX ? 1 : graph->nodes[parent_index].depth + 1;
    if (record->depth > NAMESPACE_DEPTH) return deny("namespace-limit");
    record->device = type == UACPI_OBJECT_DEVICE;
    status = namespace_path(node, snapshot, &record->path);
    if (status != UACPI_STATUS_OK) return status;
    if (record->device) {
        uacpi_object *sta;
        status = namespace_static(node, "_STA", 1, &sta);
        if (status != UACPI_STATUS_OK) return status;
        uacpi_u64 flags = 15;
        record->status_default = sta == NULL;
        if (sta) {
            status = uacpi_object_get_integer(sta, &flags);
            uacpi_object_unref(sta);
            if (status != UACPI_STATUS_OK) return deny("namespace-status");
        }
        if (flags & ~31ull) return deny("namespace-status");
        if ((flags & 11) != 11) return deny("namespace-disabled");
        record->status = (uint32_t)flags;
    }
    *out = graph->node_count++;
    return UACPI_STATUS_OK;
}

static uacpi_status namespace_identity(uacpi_namespace_node *node, int root,
                                        struct result_snapshot *snapshot, size_t *out)
{
    uacpi_object *hid;
    uacpi_status status = namespace_static(node, "_HID", 0, &hid);
    if (status != UACPI_STATUS_OK) return status;
    uacpi_data_view text;
    char decoded[8];
    const char *value = NULL;
    if (uacpi_object_get_type(hid) == UACPI_OBJECT_INTEGER) {
        uacpi_u64 integer;
        status = uacpi_object_get_integer(hid, &integer);
        if (status == UACPI_STATUS_OK && integer <= UINT32_MAX) {
            uacpi_eisa_id_to_string((uacpi_u32)integer, decoded);
            value = decoded;
        }
    } else if (uacpi_object_get_type(hid) == UACPI_OBJECT_STRING &&
               !uacpi_object_is_aml_namepath(hid)) {
        status = uacpi_object_get_string(hid, &text);
        if (status == UACPI_STATUS_OK && text.length == 8) value = text.text;
    }
    int matches = value && (root ? (memcmp(value, "PNP0A08", 8) == 0 ||
                                   memcmp(value, "PNP0A03", 8) == 0) :
                                  memcmp(value, "PNP0C0F", 8) == 0);
    if (!matches) status = deny("namespace-identity");
    else status = snapshot_result(hid, 1, snapshot, out);
    uacpi_object_unref(hid);
    return status;
}

static uacpi_status namespace_resources(uacpi_namespace_node *node,
                                         struct result_snapshot *snapshot, size_t *out)
{
    uacpi_object *crs;
    uacpi_status status = namespace_static(node, "_CRS", 0, &crs);
    if (status != UACPI_STATUS_OK) return status;
    if (uacpi_object_get_type(crs) != UACPI_OBJECT_BUFFER) status = deny("namespace-resources");
    else status = snapshot_result(crs, 1, snapshot, out);
    uacpi_object_unref(crs);
    return status;
}

static uacpi_status namespace_query(const char *path, uacpi_namespace_node **query,
                                     uacpi_namespace_node **scope)
{
    if (path[0] != '\\' || strnlen(path, NAMESPACE_PATH) == NAMESPACE_PATH)
        return deny("namespace-path");
    uacpi_status status = uacpi_namespace_node_find(NULL, path, query);
    if (status != UACPI_STATUS_OK) return status;
    uacpi_object_name name = uacpi_namespace_node_name(*query);
    if (memcmp(name.text, "_PRT", 4) != 0 || uacpi_namespace_node_is_alias(*query))
        return deny("namespace-query");
    *scope = uacpi_namespace_node_parent(*query);
    uacpi_object_type type;
    status = uacpi_namespace_node_type(*scope, &type);
    if (status != UACPI_STATUS_OK) return status;
    return type == UACPI_OBJECT_DEVICE ? UACPI_STATUS_OK : deny("namespace-type");
}

static uacpi_status snapshot_namespace(uacpi_namespace_node *query, uacpi_namespace_node *scope,
                                        uacpi_object *result, struct result_snapshot *snapshot,
                                        struct namespace_snapshot *graph)
{
    uacpi_status status = namespace_node(scope, 1, snapshot, graph, &graph->scope);
    if (status != UACPI_STATUS_OK) return status;
    if (!graph->nodes[graph->scope].device || uacpi_namespace_node_parent(query) != scope)
        return deny("namespace-type");
    status = namespace_path(query, snapshot, &graph->query);
    if (status == UACPI_STATUS_OK) status = namespace_identity(scope, 1, snapshot, &graph->hid);
    if (status == UACPI_STATUS_OK) status = namespace_resources(scope, snapshot, &graph->crs);
    if (status != UACPI_STATUS_OK) return status;
    uacpi_object_array rows;
    status = uacpi_object_get_package(result, &rows);
    if (status != UACPI_STATUS_OK) return deny("namespace-shape");
    if (rows.count > NAMESPACE_ROUTES) return deny("namespace-limit");
    graph->row_count = rows.count;
    for (size_t i = 0; i < rows.count; i++) {
        status = namespace_tick(graph);
        if (status != UACPI_STATUS_OK) return status;
        uacpi_object_array row;
        status = uacpi_object_get_package(rows.objects[i], &row);
        if (status != UACPI_STATUS_OK || row.count != 4) return deny("namespace-shape");
        uacpi_object *source = row.objects[2];
        graph->row_links[i] = SIZE_MAX;
        if (uacpi_object_get_type(source) == UACPI_OBJECT_INTEGER) {
            uacpi_u64 integer;
            status = uacpi_object_get_integer(source, &integer);
            if (status != UACPI_STATUS_OK || integer != 0) return deny("namespace-source");
            continue;
        }
        if (!uacpi_object_is_aml_namepath(source)) return deny("namespace-source");
        uacpi_namespace_node *target;
        uacpi_data_view text; status = uacpi_object_get_string(source, &text); if (status == UACPI_STATUS_OK) status = uacpi_namespace_node_find(scope, text.text, &target);
        if (status != UACPI_STATUS_OK) return status;
        size_t node;
        status = namespace_node(target, 1, snapshot, graph, &node);
        if (status != UACPI_STATUS_OK) return status;
        if (!graph->nodes[node].device) return deny("namespace-type");
        size_t link = 0;
        while (link < graph->link_count && graph->links[link].node != node) link++;
        if (link == graph->link_count) {
            if (link == NAMESPACE_LINKS) return deny("namespace-limit");
            graph->links[link].node = node;
            status = namespace_identity(target, 0, snapshot, &graph->links[link].hid);
            if (status == UACPI_STATUS_OK)
                status = namespace_resources(target, snapshot, &graph->links[link].crs);
            if (status != UACPI_STATUS_OK) return status;
            graph->link_count++;
        }
        graph->row_links[i] = link;
    }
    /* No further engine access occurs before reset; only copied values print. */
    for (size_t i = 0; i < graph->node_count; i++) graph->nodes[i].node = NULL;
    return UACPI_STATUS_OK;
}

static void print_namespace_text(const struct result_snapshot *snapshot, struct copied_text text)
{
    putchar('"');
    for (size_t i = 0; i < text.length; i++) printf("%02x", snapshot->bytes[text.offset + i]);
    putchar('"');
}
static void print_namespace_index(size_t index)
{
    if (index == SIZE_MAX) fputs("null", stdout);
    else printf("%zu", index);
}
static void print_namespace(const struct result_snapshot *snapshot, const struct namespace_snapshot *graph)
{
    fputs("{\"query_hex\":", stdout); print_namespace_text(snapshot, graph->query);
    printf(",\"scope\":%zu,\"steps\":%zu,\"hid\":{", graph->scope, graph->steps);
    print_result(snapshot, graph->hid); fputs("},\"crs\":{", stdout);
    print_result(snapshot, graph->crs); fputs("},\"nodes\":[", stdout);
    for (size_t i = 0; i < graph->node_count; i++) {
        const struct namespace_node *node = &graph->nodes[i];
        if (i) putchar(',');
        fputs("{\"path_hex\":", stdout); print_namespace_text(snapshot, node->path);
        fputs(",\"parent\":", stdout); print_namespace_index(node->parent);
        printf(",\"device\":%s,\"sta\":%u,\"sta_default\":%s}", node->device ? "true" : "false",
               node->status, node->status_default ? "true" : "false");
    }
    fputs("],\"links\":[", stdout);
    for (size_t i = 0; i < graph->link_count; i++) {
        if (i) putchar(',');
        printf("{\"node\":%zu,\"hid\":{", graph->links[i].node);
        print_result(snapshot, graph->links[i].hid); fputs("},\"crs\":{", stdout);
        print_result(snapshot, graph->links[i].crs); fputs("}}", stdout);
    }
    fputs("],\"row_links\":[", stdout);
    for (size_t i = 0; i < graph->row_count; i++) {
        if (i) putchar(',');
        print_namespace_index(graph->row_links[i]);
    }
    fputs("]}", stdout);
}
