import customtkinter as ctk
from ui import theme


class TreeSelectorWidget(ctk.CTkScrollableFrame):
    """Interactive scrollable checkbox tree list displaying inferred folder structure."""

    def __init__(self, master, tree_root, **kwargs):
        super().__init__(master, fg_color=theme.BG_SECONDARY, corner_radius=theme.CORNER_RADIUS, **kwargs)
        self.tree_root = tree_root

        # Maps to track tree relationships and widgets
        self.nodes = {}           # unique_id -> TreeNode
        self.vars = {}            # unique_id -> ctk.BooleanVar
        self.checkboxes = {}      # unique_id -> ctk.CTkCheckBox
        self.frames = {}          # unique_id -> ctk.CTkFrame
        self.toggle_buttons = {}  # unique_id -> ctk.CTkButton
        self.parents = {}         # unique_id -> parent_id
        self.children = {}        # unique_id -> list of child_ids
        self.expanded = {}        # unique_id -> bool
        self.depths = {}          # unique_id -> int
        
        # Parse tree structure to flat maps
        self._parse_tree(self.tree_root, parent_id=None, depth=0)
        
        # Initial render
        self._draw_tree()

    def _parse_tree(self, node, parent_id=None, depth=0):
        # Generate a unique ID based on name and path
        node_id = node.url if node.url else f"dir_{node.name}_{depth}"
        
        # De-duplicate node_id
        counter = 1
        original_id = node_id
        while node_id in self.nodes:
            node_id = f"{original_id}_{counter}"
            counter += 1

        self.nodes[node_id] = node
        self.parents[node_id] = parent_id
        self.expanded[node_id] = (depth < 2) # Expand root and first level by default
        self.depths[node_id] = depth
        self.children[node_id] = []
        
        # Initialize checkbox variable
        var = ctk.BooleanVar(value=True)
        self.vars[node_id] = var

        if parent_id is not None:
            self.children[parent_id].append(node_id)

        # Recurse children
        for child_key in sorted(node.children.keys()):
            self._parse_tree(node.children[child_key], parent_id=node_id, depth=depth + 1)

    def _draw_tree(self):
        # Clear existing widgets
        for widget in self.winfo_children():
            widget.destroy()

        self.checkboxes.clear()
        self.frames.clear()
        self.toggle_buttons.clear()

        # Render rows starting from root
        root_id = list(self.nodes.keys())[0]
        self._render_node_row(root_id)

    def _render_node_row(self, node_id):
        node = self.nodes[node_id]
        depth = self.depths[node_id]
        has_children = len(self.children[node_id]) > 0

        # Create row frame
        row_frame = ctk.CTkFrame(self, fg_color="transparent", height=28)
        row_frame.pack(fill="x", anchor="w", pady=1)
        row_frame.pack_propagate(False)
        self.frames[node_id] = row_frame

        # Indent spacer
        ctk.CTkLabel(row_frame, text="", width=depth * 20).pack(side="left")

        # Toggle collapse/expand button
        if has_children:
            icon = "▼" if self.expanded[node_id] else "▶"
            btn = ctk.CTkButton(
                row_frame, text=icon, width=16, height=16,
                fg_color="transparent", text_color=theme.TEXT_SECONDARY,
                hover_color=theme.BG_TERTIARY, font=("Consolas", 10),
                command=lambda nid=node_id: self._toggle_expand(nid)
            )
            btn.pack(side="left", padx=(0, 4))
            self.toggle_buttons[node_id] = btn
        else:
            # Bullet/page spacer icon
            ctk.CTkLabel(
                row_frame, text="•", font=theme.FONT_SUBHEADING,
                text_color=theme.TEXT_DISABLED, width=16
            ).pack(side="left", padx=(0, 4))

        # Build detailed name string
        size_str = ""
        if node.est_size_kb > 0:
            if node.est_size_kb >= 1024:
                size_str = f" [{node.est_size_kb / 1024.0:.1f} MB]"
            else:
                size_str = f" [{int(node.est_size_kb)} KB]"

        if node.node_type == "Folder":
            counts = f" (📁 {node.page_count} pages"
            if node.image_count > 0:
                counts += f", 🖼️ {node.image_count} imgs"
            if node.product_count > 0:
                counts += f", 🛍️ {node.product_count} prods"
            counts += ")"
            node_label = f"{node.name}{counts}{size_str}"
        elif node.node_type == "Product":
            counts = f" (🛍️ Product"
            if node.image_count > 0:
                counts += f" - 🖼️ {node.image_count} imgs"
            counts += ")"
            node_label = f"{node.name}{counts}{size_str}"
        else: # Page
            counts = f" (📄 Page"
            if node.image_count > 0:
                counts += f" - 🖼️ {node.image_count} imgs"
            counts += ")"
            node_label = f"{node.name}{counts}{size_str}"

        # Checkbox
        chk = ctk.CTkCheckBox(
            row_frame, text=node_label, font=theme.FONT_SMALL,
            variable=self.vars[node_id], height=18, checkbox_width=14, checkbox_height=14,
            border_color=theme.BORDER_COLOR, hover_color=theme.BG_TERTIARY,
            command=lambda nid=node_id: self._on_checkbox_changed(nid)
        )
        chk.pack(side="left", fill="x", expand=True)
        self.checkboxes[node_id] = chk

        # Render children if expanded
        if self.expanded[node_id] or not has_children:
            for child_id in self.children[node_id]:
                self._render_node_row(child_id)

    def _toggle_expand(self, node_id):
        self.expanded[node_id] = not self.expanded[node_id]
        self._draw_tree()

    def _on_checkbox_changed(self, node_id):
        val = self.vars[node_id].get()
        # Cascade down to all children recursively
        self._cascade_down(node_id, val)
        # Cascade up to parents
        self._cascade_up(node_id)

    def _cascade_down(self, node_id, value):
        for child_id in self.children[node_id]:
            self.vars[child_id].set(value)
            self._cascade_down(child_id, value)

    def _cascade_up(self, node_id):
        parent_id = self.parents[node_id]
        if parent_id is None:
            return

        siblings = self.children[parent_id]
        all_checked = all(self.vars[sid].get() for sid in siblings)
        
        # Update parent state
        self.vars[parent_id].set(all_checked)
        
        # Continue up
        self._cascade_up(parent_id)

    def get_selected_urls(self) -> set:
        """Returns all checked leaf node URLs."""
        selected = set()
        for node_id, node in self.nodes.items():
            if node.url and self.vars[node_id].get():
                selected.add(node.url)
        return selected
