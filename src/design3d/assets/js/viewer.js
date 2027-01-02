// design3d babylonjs viewer: scene tree panel, selection, visibility, opacity, color, camera tools
// (orthographic or perspective projection, orbit, free and pedestrian cameras) and view cube.
// Called by the page template once the babylonjs scene is built:
//   design3dViewer({scene, camera, canvas, data, meshes, lines, axes});
// - data: babylon_data of the model, whose optional "tree" gives the hierarchy of its primitives
// - meshes, lines: babylonjs meshes in the order of data.meshes and data.lines
// - axes: root node of the axes helper
function design3dViewer(ctx) {
   "use strict";
   var scene = ctx.scene, camera = ctx.camera, data = ctx.data;
   var HIGHLIGHT = new BABYLON.Color3(0.15, 0.3, 0.6);
   var nodes = [];             // every tree node, in display order
   var meshToNode = new Map(); // babylon mesh uniqueId -> deepest node owning it
   var selection = [];         // selected nodes, the last one being the active one

   // ---------------------------------------------------------------- tree model
   function makeNode(name, type, parent) {
      var node = {name: name, type: type, parent: parent, children: [], meshes: [], lines: [],
                  visible: true, expanded: false, row: null, childrenEl: null, checkbox: null};
      nodes.push(node);
      if (parent) parent.children.push(node);
      return node;
   }

   function displayName(name, type, index) {
      return name ? name : type + " " + (index + 1);
   }

   function addMesh(node, mesh) {
      node.meshes.push(mesh);
      meshToNode.set(mesh.uniqueId, node);
      // Shells displayed with merge_meshes=False: one child mesh per face
      var faces = mesh.getChildMeshes(true);
      if (faces.length && node.children.length === 0) {
         faces.forEach(function (face, i) {
            addMesh(makeNode(displayName(face.name, "Face", i), "Face", node), face);
         });
      }
   }

   function buildFromTree(items, parent) {
      items.forEach(function (item, i) {
         var node = makeNode(displayName(item.name, item.type, i), item.type, parent);
         item.meshes.forEach(function (index) { if (ctx.meshes[index]) addMesh(node, ctx.meshes[index]); });
         item.lines.forEach(function (index) { if (ctx.lines[index]) node.lines.push(ctx.lines[index]); });
         buildFromTree(item.children || [], node);
      });
   }

   var root = makeNode(data.title || "Model", "Model", null);
   root.expanded = true;
   if (data.tree) {
      buildFromTree(data.tree, root);
   } else {
      // Data without hierarchy (moving volume models...): one node per mesh and line
      ctx.meshes.forEach(function (mesh, i) { addMesh(makeNode(displayName(mesh.name, "Mesh", i), "Mesh", root), mesh); });
      ctx.lines.forEach(function (line, i) { makeNode("Line " + (i + 1), "Line", root).lines.push(line); });
   }
   if (root.children.length === 1) root.children[0].expanded = true;

   // Original appearance, to reset nodes
   ctx.meshes.forEach(function (mesh) {
      [mesh].concat(mesh.getChildMeshes(false)).forEach(function (m) {
         if (!m.material) return;
         m.metadata = m.metadata || {};
         m.metadata.d3d = {color: m.material.diffuseColor.clone(), alpha: m.material.alpha,
                           edgesAlpha: m.edgesColor ? m.edgesColor.a : 1};
      });
   });

   function walk(node, fn) {
      fn(node);
      node.children.forEach(function (child) { walk(child, fn); });
   }

   // Meshes and lines of a node and its descendants
   function nodeMeshes(node) {
      var result = new Set();
      walk(node, function (n) {
         n.meshes.forEach(function (m) {
            result.add(m);
            m.getChildMeshes(false).forEach(function (c) { result.add(c); });
         });
      });
      return Array.from(result);
   }

   function nodeLines(node) {
      var result = [];
      walk(node, function (n) { result.push.apply(result, n.lines); });
      return result;
   }

   function geometryMeshes(node) {
      return nodeMeshes(node).filter(function (m) { return m.getTotalVertices() > 0; });
   }

   // ---------------------------------------------------------------- DOM
   function el(tag, attrs, text) {
      var e = document.createElement(tag);
      Object.keys(attrs || {}).forEach(function (k) { e.setAttribute(k, attrs[k]); });
      if (text !== undefined) e.textContent = text;
      return e;
   }

   var panel = el("aside", {id: "d3d-panel"});
   var header = el("header");
   header.appendChild(el("div", {id: "d3d-title", title: root.name}, root.name));
   var search = el("input", {id: "d3d-search", type: "search", placeholder: "Filter by name..."});
   header.appendChild(search);
   var treeEl = el("div", {id: "d3d-tree", tabindex: "0"});
   var props = el("section", {id: "d3d-props", hidden: ""});
   panel.appendChild(header);
   panel.appendChild(treeEl);
   panel.appendChild(props);
   document.body.insertBefore(panel, ctx.canvas);

   function nodeColor(node) {
      var meshes = geometryMeshes(node);
      return meshes.length && meshes[0].material ? meshes[0].material.diffuseColor.toHexString() : null;
   }

   function renderRow(node, depth) {
      var row = el("div", {"class": "d3d-row"});
      row.style.paddingLeft = (4 + 14 * depth) + "px";
      var caret = el("span", {"class": "d3d-caret"}, node.children.length ? (node.expanded ? "▾" : "▸") : "");
      var checkbox = el("input", {type: "checkbox", title: "Show / hide (Space or H)"});
      checkbox.checked = node.visible;
      row.appendChild(caret);
      row.appendChild(checkbox);
      var color = nodeColor(node);
      if (color && node.children.length === 0) {
         var swatch = el("span", {"class": "d3d-swatch"});
         swatch.style.background = color;
         row.appendChild(swatch);
         node.swatch = swatch;
      }
      row.appendChild(el("span", {"class": "d3d-label", title: node.name}, node.name));
      if (node.type !== node.name && node.parent) row.appendChild(el("span", {"class": "d3d-type"}, node.type));
      caret.addEventListener("click", function (e) { e.stopPropagation(); toggleExpanded(node); });
      checkbox.addEventListener("click", function (e) { e.stopPropagation(); setVisible(node, checkbox.checked); });
      row.addEventListener("click", function (e) { select(node, e.ctrlKey || e.metaKey); });
      row.addEventListener("dblclick", function () { focus(node); });
      node.row = row;
      node.caret = caret;
      node.checkbox = checkbox;
      updateRowState(node);
      if (selection.indexOf(node) >= 0) row.classList.add("d3d-selected");
      return row;
   }

   // Children rows are only built when a node is expanded: shells may have thousands of faces
   function renderChildren(node, depth) {
      var container = el("div", {"class": "d3d-children"});
      node.childrenEl = container;
      node.childrenDepth = depth;
      node.rendered = node.expanded;
      if (!node.expanded) {
         container.classList.add("d3d-collapsed");
         return container;
      }
      node.children.forEach(function (child) {
         if (child.filteredOut) return;
         container.appendChild(renderRow(child, depth + 1));
         if (child.children.length) container.appendChild(renderChildren(child, depth + 1));
      });
      return container;
   }

   function renderTree() {
      nodes.forEach(function (n) { n.row = null; n.checkbox = null; n.childrenEl = null; n.swatch = null; });
      treeEl.textContent = "";
      treeEl.appendChild(renderRow(root, 0));
      treeEl.appendChild(renderChildren(root, 0));
   }

   function toggleExpanded(node, expanded) {
      if (!node.children.length) return;
      node.expanded = expanded === undefined ? !node.expanded : expanded;
      if (!node.childrenEl) return;
      if (node.expanded && !node.rendered) {
         var previous = node.childrenEl;
         previous.replaceWith(renderChildren(node, node.childrenDepth));
      }
      node.childrenEl.classList.toggle("d3d-collapsed", !node.expanded);
      node.caret.textContent = node.expanded ? "▾" : "▸";
   }

   function reveal(node) {
      var ancestors = [];
      for (var p = node.parent; p; p = p.parent) ancestors.unshift(p);
      ancestors.forEach(function (a) { toggleExpanded(a, true); });
      if (node.row) node.row.scrollIntoView({block: "nearest"});
   }

   // Number of nodes with geometry shown and in total among a node and its descendants
   function visibilityCount(node) {
      var count = {shown: 0, total: 0};
      walk(node, function (n) { if (n.meshes.length || n.lines.length) { count.total++; if (n.visible) count.shown++; } });
      return count;
   }

   // A node is shown when part of it is
   function isShown(node) { return visibilityCount(node).shown > 0; }

   // Checkbox state: checked, unchecked or indeterminate when descendants are mixed
   function updateRowState(node) {
      if (!node.checkbox) return;
      var count = visibilityCount(node);
      node.checkbox.checked = count.shown > 0;
      node.checkbox.indeterminate = count.shown > 0 && count.shown < count.total;
      node.row.classList.toggle("d3d-hidden", count.shown === 0);
   }

   function updateAncestorsState(node) {
      for (var n = node; n; n = n.parent) updateRowState(n);
   }

   // ---------------------------------------------------------------- actions
   function setVisible(node, visible) {
      walk(node, function (n) {
         n.visible = visible;
         n.meshes.forEach(function (m) { m.isVisible = visible; });
         n.lines.forEach(function (l) { l.isVisible = visible; });
         updateRowState(n);
      });
      // A shell mesh with face children: the faces follow the shell
      nodeMeshes(node).forEach(function (m) { m.isVisible = visible; });
      updateAncestorsState(node);
      if (selection.some(function (n) { return isInside(node, n) || isInside(n, node); })) renderProps();
   }

   // Whether a node is the given ancestor or one of its descendants
   function isInside(node, ancestor) {
      for (var n = node; n; n = n.parent) if (n === ancestor) return true;
      return false;
   }

   // Hides the nodes when one of them is shown, shows them otherwise
   function toggleVisible(nodesToToggle) {
      if (!nodesToToggle.length) return;
      var visible = !nodesToToggle.some(isShown);
      nodesToToggle.forEach(function (n) { setVisible(n, visible); });
   }

   function showAll() { setVisible(root, true); }

   // Shows only the given node or nodes
   function isolate(nodesToShow) {
      setVisible(root, false);
      [].concat(nodesToShow).forEach(function (n) { setVisible(n, true); });
   }

   function setAlpha(node, alpha) {
      nodeMeshes(node).forEach(function (m) {
         if (!m.material) return;
         m.material.alpha = alpha;
         if (m.edgesColor && m.metadata && m.metadata.d3d) m.edgesColor.a = m.metadata.d3d.edgesAlpha * alpha;
      });
   }

   function setColor(node, hex) {
      var color = BABYLON.Color3.FromHexString(hex);
      nodeMeshes(node).forEach(function (m) { if (m.material) m.material.diffuseColor = color.clone(); });
      walk(node, function (n) { if (n.swatch) n.swatch.style.background = hex; });
   }

   function resetAppearance(node) {
      nodeMeshes(node).forEach(function (m) {
         var orig = m.metadata && m.metadata.d3d;
         if (!orig) return;
         m.material.diffuseColor = orig.color.clone();
         m.material.alpha = orig.alpha;
         if (m.edgesColor) m.edgesColor.a = orig.edgesAlpha;
      });
      walk(node, function (n) { if (n.swatch) n.swatch.style.background = nodeColor(n); });
   }

   function highlight(node, on) {
      if (!node) return;
      nodeMeshes(node).forEach(function (m) {
         if (m.material) m.material.emissiveColor = on ? HIGHLIGHT : BABYLON.Color3.Black();
      });
   }

   // Selects a node, or clears the selection when node is null. With additive (Ctrl or Cmd click), the node is
   // added to the selection, or removed from it when it was already selected.
   function select(node, additive) {
      var previous = selection;
      if (!additive) selection = node ? [node] : [];
      else if (node && selection.indexOf(node) >= 0) selection = selection.filter(function (n) { return n !== node; });
      else if (node) selection = selection.concat([node]);
      previous.forEach(function (n) {
         highlight(n, false);
         if (n.row) n.row.classList.remove("d3d-selected");
      });
      // Highlighted again after the removed nodes: a selected node may share meshes with them
      selection.forEach(function (n) {
         if (n !== root) highlight(n, true);
         if (n.row) n.row.classList.add("d3d-selected");
      });
      if (node && selection.indexOf(node) >= 0) reveal(node);
      renderProps();
   }

   // Bounding box of a node or a list of nodes
   function boundingBox(node, visibleOnly) {
      var min = null, max = null;
      var objects = [];
      [].concat(node).forEach(function (n) { objects.push.apply(objects, geometryMeshes(n).concat(nodeLines(n))); });
      objects.forEach(function (m) {
         if (visibleOnly && !m.isVisible) return;
         m.computeWorldMatrix(true);
         var box = m.getBoundingInfo().boundingBox;
         min = min ? BABYLON.Vector3.Minimize(min, box.minimumWorld) : box.minimumWorld.clone();
         max = max ? BABYLON.Vector3.Maximize(max, box.maximumWorld) : box.maximumWorld.clone();
      });
      return min ? {min: min, max: max} : null;
   }

   // Zooms on a node or a list of nodes, the whole model by default
   function focus(node) {
      if (!node || (Array.isArray(node) && !node.length)) node = root;
      if (cameraMode !== "orbit") setCameraMode("orbit");
      var box = boundingBox(node, true) || boundingBox(node, false);
      if (!box) return;
      var center = box.min.add(box.max).scale(0.5);
      var radius = Math.max(box.max.subtract(box.min).length() / 2, 1e-6 * data.max_length);
      var direction = camera.position.subtract(camera.target);
      camera.setTarget(center);
      camera.radius = 1.1 * radius / Math.sin(camera.fov / 2);
      if (direction.length() > 0) camera.setPosition(center.add(direction.normalize().scale(camera.radius)));
   }

   // ---------------------------------------------------------------- views and projection
   var TAU = 2 * Math.PI;
   var viewAnimation = null;

   function stopViewAnimation() {
      if (viewAnimation) scene.onBeforeRenderObservable.remove(viewAnimation);
      viewAnimation = null;
   }

   // Turn the camera to look at its target along -direction (z up), animated unless animate is false
   function setView(direction, animate) {
      stopViewAnimation();
      if (cameraMode !== "orbit") {
         setLook(direction.negate());
         return;
      }
      // Same view with beta in [0, pi]: the camera has no beta limits, so it may have been turned over the poles
      var alpha0 = camera.alpha, beta0 = ((camera.beta % TAU) + TAU) % TAU;
      if (beta0 > Math.PI) { beta0 = TAU - beta0; alpha0 += Math.PI; }
      camera.setPosition(camera.target.add(direction.normalize().scale(camera.radius)));
      if (animate === false) return;
      var beta1 = camera.beta;
      // Shortest rotation around the z axis
      var alpha1 = alpha0 + ((((camera.alpha - alpha0) % TAU) + TAU + Math.PI) % TAU - Math.PI);
      camera.alpha = alpha0;
      camera.beta = beta0;
      var start = performance.now();
      viewAnimation = scene.onBeforeRenderObservable.add(function () {
         var t = Math.min((performance.now() - start) / 300, 1), s = t * t * (3 - 2 * t);
         camera.alpha = alpha0 + (alpha1 - alpha0) * s;
         camera.beta = beta0 + (beta1 - beta0) * s;
         if (t >= 1) stopViewAnimation();
      });
   }

   // Orthographic projection by default. Its half height is the one of the perspective view at the target, so
   // zooming changes the camera radius in both modes, and switching projection keeps the scale of the model.
   var perspectiveClip = {minZ: camera.minZ, maxZ: camera.maxZ};
   function updateOrthographic() {
      if (camera.mode !== BABYLON.Camera.ORTHOGRAPHIC_CAMERA) return;
      var halfHeight = camera.radius * Math.tan(camera.fov / 2);
      var halfWidth = halfHeight * ctx.engine.getAspectRatio(camera);
      camera.orthoTop = halfHeight;
      camera.orthoBottom = -halfHeight;
      camera.orthoLeft = -halfWidth;
      camera.orthoRight = halfWidth;
      // No near plane cutting the model when zooming in: in orthographic projection the camera may be inside it
      camera.minZ = -10 * data.max_length;
      camera.maxZ = camera.radius + 10 * data.max_length;
   }
   scene.onBeforeRenderObservable.add(updateOrthographic);

   function setOrthographic(orthographic) {
      camera.mode = orthographic ? BABYLON.Camera.ORTHOGRAPHIC_CAMERA : BABYLON.Camera.PERSPECTIVE_CAMERA;
      if (orthographic) {
         updateOrthographic();
      } else {
         camera.minZ = perspectiveClip.minZ;
         camera.maxZ = perspectiveClip.maxZ;
      }
   }

   function togglePerspective() {
      setOrthographic(camera.mode !== BABYLON.Camera.ORTHOGRAPHIC_CAMERA);
      return camera.mode === BABYLON.Camera.PERSPECTIVE_CAMERA;
   }
   setOrthographic(true);

   // ---------------------------------------------------------------- orbit pivot
   // Dragging in the 3D view orbits around the point of the model under the cursor, or around the camera target
   // when the cursor is in the void, and a marker shows this pivot during the rotation. The babylonjs camera turns
   // around its target: after each rotation of the camera, its target is moved so that the pivot stays still.
   var orbitAtCursor = true;
   var pivot = null; // {point, alpha, beta} while the left button is down in the 3D view
   var pivotMarker = BABYLON.MeshBuilder.CreateSphere("d3dPivot", {diameter: 1, segments: 12}, scene);
   var pivotMaterial = new BABYLON.StandardMaterial("d3dPivotMaterial", scene);
   pivotMaterial.disableLighting = true;
   pivotMaterial.alpha = 0.85;
   pivotMarker.material = pivotMaterial;
   // Outlined to stand out from parts of the same color
   pivotMarker.renderOutline = true;
   pivotMarker.outlineWidth = 0.12;
   pivotMarker.isPickable = false;
   // Second rendering group, drawn after clearing the depth buffer: the marker stays visible inside the model
   pivotMarker.renderingGroupId = 1;
   pivotMarker.setEnabled(false);

   // Orthonormal frame of the camera for the angles alpha and beta: the derivatives of its direction from the
   // target with respect to alpha and beta, and this direction, as computed by the babylonjs ArcRotateCamera.
   // The rotation from the Y axis to the up vector is computed here as the camera does, rather than read from a
   // private field of the camera whose name changes between babylonjs versions.
   var yToUpMatrix = new BABYLON.Matrix();
   function orbitFrame(alpha, beta) {
      var ca = Math.cos(alpha), sa = Math.sin(alpha), cb = Math.cos(beta), sb = Math.sin(beta);
      BABYLON.Matrix.RotationAlignToRef(BABYLON.Vector3.UpReadOnly, camera.upVector, yToUpMatrix);
      return [new BABYLON.Vector3(-sa, 0, ca), new BABYLON.Vector3(ca * cb, -sb, sa * cb),
              new BABYLON.Vector3(ca * sb, cb, sa * sb)].map(function (v) {
         return BABYLON.Vector3.TransformNormal(v, yToUpMatrix);
      });
   }

   // Point of the visible model under the pointer, or null
   function pointUnderCursor() {
      var pick = scene.pick(scene.pointerX, scene.pointerY, function (m) {
         return m.isPickable && m.isVisible && m.isEnabled() && m !== pivotMarker;
      });
      return pick && pick.hit ? pick.pickedPoint : null;
   }

   function startOrbit() {
      stopViewAnimation();
      var point = orbitAtCursor ? pointUnderCursor() : null;
      pivot = {point: point || camera.target.clone(), alpha: camera.alpha, beta: camera.beta};
   }

   function endOrbit() {
      pivot = null;
      pivotMarker.setEnabled(false);
   }

   // The rotation of the camera since the last frame, applied to its target around the pivot
   camera.onAfterCheckInputsObservable.add(function () {
      if (!pivot || (camera.alpha === pivot.alpha && camera.beta === pivot.beta)) return;
      var f0 = orbitFrame(pivot.alpha, pivot.beta), f1 = orbitFrame(camera.alpha, camera.beta);
      var offset = camera.target.subtract(pivot.point), rotated = BABYLON.Vector3.Zero();
      for (var i = 0; i < 3; i++) rotated.addInPlace(f1[i].scale(BABYLON.Vector3.Dot(offset, f0[i])));
      camera.target.copyFrom(pivot.point.add(rotated));
      pivot.alpha = camera.alpha;
      pivot.beta = camera.beta;
      pivotMarker.position.copyFrom(pivot.point);
      pivotMarker.setEnabled(true);
   });

   // Constant size of the marker on the screen: 2.5% of the height of the view
   scene.onBeforeRenderObservable.add(function () {
      if (!pivotMarker.isEnabled()) return;
      var depth = camera.radius;
      if (camera.mode === BABYLON.Camera.PERSPECTIVE_CAMERA) {
         var forward = camera.target.subtract(camera.position).normalize();
         depth = Math.max(BABYLON.Vector3.Dot(pivotMarker.position.subtract(camera.position), forward), camera.minZ);
      }
      pivotMarker.scaling.setAll(0.05 * depth * Math.tan(camera.fov / 2));
   });

   function toggleOrbitAtCursor() {
      orbitAtCursor = !orbitAtCursor;
      return orbitAtCursor;
   }

   // ---------------------------------------------------------------- free and pedestrian cameras
   // Besides the orbit camera, a free camera flies through the model and a pedestrian camera walks on it at the
   // eye height of a person, climbing steps, falling from edges and stopped by walls. Both look around by dragging
   // in the view and move with the keys W A S D (Z Q S D on an AZERTY keyboard) or the arrows, E and Q flying up
   // and down, Shift running. The pedestrian dimensions are in meters, the length unit of design3d.
   // With the collisions, on by default, both cameras slide along the surfaces of the model instead of crossing
   // them; without them, the pedestrian still walks on the ground but goes through the walls, and a camera in a
   // part can get out of it.
   // The babylonjs inputs of its free cameras turn them around the y axis: this camera has none, the viewer moves
   // it and points it at a locked target, which keeps the z axis up.
   var EYE_HEIGHT = 1.65, STEP_HEIGHT = 0.4, WALL_DISTANCE = 0.3, WALK_SPEED = 1.4, GRAVITY = 9.81, RUN = 3;
   var MOVE_KEYS = {KeyW: [1, 0, 0], ArrowUp: [1, 0, 0], KeyS: [-1, 0, 0], ArrowDown: [-1, 0, 0],
                    KeyA: [0, -1, 0], ArrowLeft: [0, -1, 0], KeyD: [0, 1, 0], ArrowRight: [0, 1, 0],
                    KeyE: [0, 0, 1], KeyQ: [0, 0, -1]};
   var cameraMode = "orbit";       // orbit, free or pedestrian
   var flyCamera = new BABYLON.UniversalCamera("d3dFlyCamera", camera.position.clone(), scene);
   flyCamera.inputs.clear();
   flyCamera.upVector = new BABYLON.Vector3(0, 0, 1);
   flyCamera.fov = camera.fov;
   flyCamera.lockedTarget = new BABYLON.Vector3();
   var look = {yaw: 0, pitch: 0};  // heading around the z axis and elevation of the view direction
   var pressedKeys = new Set(), running = false, fallSpeed = 0, groundLevel = 0, collisions = true;
   var flySpeed = data.max_length / 8; // per second

   function lookDirection() {
      var c = Math.cos(look.pitch);
      return new BABYLON.Vector3(c * Math.cos(look.yaw), c * Math.sin(look.yaw), Math.sin(look.pitch));
   }

   function setLook(direction) {
      var d = direction.normalizeToNew();
      look.yaw = Math.atan2(d.y, d.x);
      look.pitch = Math.asin(Math.max(-1, Math.min(1, d.z)));
      clampPitch();
   }

   function clampPitch() {
      var limit = 0.499 * Math.PI;
      look.pitch = Math.max(-limit, Math.min(limit, look.pitch));
   }

   // Drag of dx, dy pixels in the view: turns the view as much as the angle these pixels cover
   function lookAround(dx, dy) {
      var anglePerPixel = flyCamera.fov / Math.max(ctx.engine.getRenderHeight(), 1);
      look.yaw -= dx * anglePerPixel;
      look.pitch -= dy * anglePerPixel;
      clampPitch();
   }

   // Meshes the camera sees and the pedestrian collides with: visible and opaque parts, not the axes and lines
   function isObstacle(m) {
      return m.isPickable && m.isVisible && m.isEnabled() && m !== pivotMarker && !(m instanceof BABYLON.LinesMesh)
         && !(ctx.axes && m.isDescendantOf(ctx.axes)) && !(m.material && m.material.alpha < 0.5);
   }

   function castRay(origin, direction, length) {
      var pick = scene.pickWithRay(new BABYLON.Ray(origin, direction, length), isObstacle);
      return pick && pick.hit ? pick : null;
   }

   // Height of the ground under a point, below the height zMax: the model, or groundLevel out of the model
   function groundUnder(x, y, zMax) {
      var pick = castRay(new BABYLON.Vector3(x, y, zMax), new BABYLON.Vector3(0, 0, -1), 20 * data.max_length);
      return pick ? pick.pickedPoint.z : groundLevel;
   }

   // Move from the points origins, sliding along the surfaces it meets closer than distance, from either side: the
   // triangles of the shells are not all oriented outward, which would tell entering a part from leaving it.
   // Horizontal moves slide horizontally, for the pedestrian.
   function collidingMove(origins, move, distance, horizontal) {
      if (!collisions) return move;
      for (var attempt = 0; attempt < 3; attempt++) {
         var length = move.length();
         if (length < 1e-9) return move;
         var direction = move.scale(1 / length), normal = null;
         for (var i = 0; i < origins.length && !normal; i++) {
            var hit = castRay(origins[i], direction, length + distance);
            // Normal turned toward the origin of the ray by babylonjs
            if (hit) normal = hit.getNormal(true, false) || BABYLON.Vector3.Zero();
         }
         if (!normal) return move;
         if (horizontal) normal.z = 0;
         if (normal.length() < 1e-6) return BABYLON.Vector3.Zero();
         normal.normalize();
         move = move.subtract(normal.scale(BABYLON.Vector3.Dot(move, normal)));
      }
      return BABYLON.Vector3.Zero();
   }

   // Move of the free camera, keeping 2% of the model size from the surfaces, at most WALL_DISTANCE
   function flyMove(move) {
      var distance = Math.min(WALL_DISTANCE, 0.02 * data.max_length);
      flyCamera.position.addInPlace(collidingMove([flyCamera.position.clone()], move, distance, false));
   }

   // Horizontal move of the pedestrian, stopped by the walls at the height of its knees or its head
   function walkMove(feet, move) {
      var p = flyCamera.position;
      return collidingMove([new BABYLON.Vector3(p.x, p.y, feet + STEP_HEIGHT + 0.05),
                            new BABYLON.Vector3(p.x, p.y, feet + EYE_HEIGHT - 0.05)], move, WALL_DISTANCE, true);
   }

   function toggleCollisions() {
      collisions = !collisions;
      return collisions;
   }

   scene.onBeforeRenderObservable.add(function () {
      if (cameraMode === "orbit") return;
      var dt = Math.min(ctx.engine.getDeltaTime() / 1000, 0.1);
      var input = [0, 0, 0];
      pressedKeys.forEach(function (code) { for (var i = 0; i < 3; i++) input[i] += MOVE_KEYS[code][i]; });
      var forward = cameraMode === "free" ? lookDirection()
                                          : new BABYLON.Vector3(Math.cos(look.yaw), Math.sin(look.yaw), 0);
      var right = new BABYLON.Vector3(Math.sin(look.yaw), -Math.cos(look.yaw), 0);
      var move = forward.scale(input[0]).add(right.scale(input[1]));
      if (cameraMode === "free") move.z += input[2];
      if (move.length() > 1) move.normalize();
      move.scaleInPlace((cameraMode === "free" ? flySpeed : WALK_SPEED) * (running ? RUN : 1) * dt);
      var position = flyCamera.position;
      if (cameraMode === "free") {
         flyMove(move);
      } else {
         var feet = position.z - EYE_HEIGHT;
         move = walkMove(feet, move);
         position.x += move.x;
         position.y += move.y;
         // Climbs the steps lower than STEP_HEIGHT, falls from higher edges
         var ground = groundUnder(position.x, position.y, feet + STEP_HEIGHT);
         if (ground >= feet) {
            feet = ground;
            fallSpeed = 0;
         } else {
            fallSpeed += GRAVITY * dt;
            feet = Math.max(ground, feet - fallSpeed * dt);
         }
         position.z = feet + EYE_HEIGHT;
      }
      flyCamera.lockedTarget.copyFrom(position.add(lookDirection()));
   });

   // Lights moving with the camera follow the active one
   var cameraLights = scene.lights.filter(function (l) { return l.parent === camera; });

   function setCameraMode(mode) {
      if (mode === cameraMode) return cameraMode;
      stopViewAnimation();
      endOrbit();
      var box = boundingBox(root, true) || boundingBox(root, false);
      // Out of the model, the ground is the plane z = 0 when the model crosses it, else the bottom of the model
      groundLevel = box && (box.min.z > 0 || box.max.z < 0) ? box.min.z : 0;
      var fromOrbit = cameraMode === "orbit";
      if (mode === "orbit") {
         // The orbit camera takes the place of the free or pedestrian one, turning around the point it looks at
         var direction = lookDirection(), hit = castRay(flyCamera.position, direction, 20 * data.max_length);
         var distance = hit ? Math.max(hit.distance, 0.01 * data.max_length) : camera.radius;
         camera.setTarget(flyCamera.position.add(direction.scale(distance)));
         camera.setPosition(flyCamera.position.clone());
         scene.activeCamera = camera;
         flyCamera.detachControl();
         camera.attachControl(ctx.canvas);
      } else {
         if (fromOrbit) {
            flyCamera.position.copyFrom(camera.position);
            setLook(camera.target.subtract(camera.position));
         }
         if (mode === "pedestrian") {
            fallSpeed = 0;
            look.pitch = 0;
            if (fromOrbit && box) {
               // On the ground, out of the model on the side of the orbit camera, looking at the model
               var center = box.min.add(box.max).scale(0.5);
               var side = camera.position.subtract(camera.target);
               side.z = 0;
               if (side.length() < 1e-9) side = new BABYLON.Vector3(0, -1, 0);
               side.normalize();
               var halfDiagonal = Math.hypot(box.max.x - box.min.x, box.max.y - box.min.y) / 2;
               var start = center.add(side.scale(halfDiagonal + 3));
               var startGround = groundUnder(start.x, start.y, box.max.z + 1);
               flyCamera.position.copyFromFloats(start.x, start.y, startGround + EYE_HEIGHT);
               setLook(side.negate());
            } else if (!fromOrbit) {
               // From the free camera, on the floor under its eye: flying to a storey and walking from there
               // reaches it without stairs, even with the eye less than EYE_HEIGHT above its floor
               var p = flyCamera.position;
               p.z = groundUnder(p.x, p.y, p.z) + EYE_HEIGHT;
            }
            flyCamera.minZ = 0.05;
         } else {
            flyCamera.minZ = 0.001 * data.max_length;
         }
         flyCamera.maxZ = 20 * data.max_length;
         flyCamera.lockedTarget.copyFrom(flyCamera.position.add(lookDirection()));
         camera.detachControl();
         scene.activeCamera = flyCamera;
      }
      cameraLights.forEach(function (l) { l.parent = scene.activeCamera; });
      pressedKeys.clear();
      cameraMode = mode;
      updateCameraUi();
      return cameraMode;
   }

   function nextCameraMode() {
      var modes = ["orbit", "free", "pedestrian"];
      return setCameraMode(modes[(modes.indexOf(cameraMode) + 1) % modes.length]);
   }

   // Looking around by dragging with the left button in the free and pedestrian modes
   var lookDrag = null;
   ctx.canvas.addEventListener("pointerdown", function (e) {
      if (cameraMode !== "orbit" && e.button === 0) lookDrag = {x: e.clientX, y: e.clientY};
   });
   window.addEventListener("pointermove", function (e) {
      if (!lookDrag || cameraMode === "orbit") return;
      lookAround(e.clientX - lookDrag.x, e.clientY - lookDrag.y);
      lookDrag = {x: e.clientX, y: e.clientY};
   });
   window.addEventListener("pointerup", function () { lookDrag = null; });
   // The wheel moves the free camera forward and backward
   ctx.canvas.addEventListener("wheel", function (e) {
      if (cameraMode !== "free") return;
      e.preventDefault();
      flyMove(lookDirection().scale(-Math.sign(e.deltaY) * 0.1 * flySpeed));
   }, {passive: false});
   document.addEventListener("keyup", function (e) {
      pressedKeys.delete(e.code);
      running = e.shiftKey;
   });
   window.addEventListener("blur", function () { pressedKeys.clear(); running = false; });

   // ---------------------------------------------------------------- view cube
   // Chamfered cube oriented as the model, in its own small canvas: its 6 faces, 12 edges and 8 corners align the
   // view on the 26 directions they face. Dragging it orbits the camera.
   var FACE_LABELS = {"1,0,0": "RIGHT", "-1,0,0": "LEFT", "0,1,0": "BACK", "0,-1,0": "FRONT",
                      "0,0,1": "TOP", "0,0,-1": "BOTTOM"};
   var CHAMFER_FLAT = 0.7; // half size of the flat part of the faces, the cube half size being 1

   function dot(a, b) { return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]; }
   function cross(a, b) { return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]; }

   // Polygon of the cube region facing d (components in -1, 0, 1). Each vertex is on the cube along one of the
   // non zero axes of d and on the chamfer along the others, and at a corner of the flat part along its zero axes.
   function viewCubeRegion(d) {
      var F = CHAMFER_FLAT;
      var nonZero = [0, 1, 2].filter(function (i) { return d[i] !== 0; });
      var zero = [0, 1, 2].filter(function (i) { return d[i] === 0; });
      var signs = [[]];
      zero.forEach(function () {
         signs = [].concat.apply([], signs.map(function (s) { return [s.concat(-1), s.concat(1)]; }));
      });
      var points = [];
      nonZero.forEach(function (onCube) {
         signs.forEach(function (s) {
            var p = [0, 0, 0];
            nonZero.forEach(function (i) { p[i] = i === onCube ? d[i] : d[i] * F; });
            zero.forEach(function (i, k) { p[i] = s[k] * F; });
            points.push(p);
         });
      });
      // Convex polygon: vertices sorted by angle around the direction
      var length = Math.sqrt(dot(d, d));
      var normal = d.map(function (v) { return v / length; });
      var u = cross(normal, Math.abs(normal[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]), w = cross(normal, u);
      function angle(p) { return Math.atan2(dot(p, w), dot(p, u)); }
      points.sort(function (a, b) { return angle(a) - angle(b); });
      return {points: points, normal: normal};
   }

   function createViewCube(container) {
      var cubeCanvas = el("canvas", {id: "d3d-viewcube",
                                     title: "Click a face, an edge or a corner to align the view, drag to orbit"});
      container.appendChild(cubeCanvas);
      var cubeEngine = new BABYLON.Engine(cubeCanvas, true, {stencil: true}, true);
      var cubeScene = new BABYLON.Scene(cubeEngine);
      cubeScene.useRightHandedSystem = true;
      cubeScene.clearColor = new BABYLON.Color4(0, 0, 0, 0);
      var cubeCamera = new BABYLON.ArcRotateCamera("viewCubeCamera", camera.alpha, camera.beta, 10,
                                                   BABYLON.Vector3.Zero(), cubeScene);
      cubeCamera.upVector = new BABYLON.Vector3(0, 0, 1);
      cubeCamera.mode = BABYLON.Camera.ORTHOGRAPHIC_CAMERA;
      cubeCamera.orthoTop = cubeCamera.orthoRight = 1.5;
      cubeCamera.orthoBottom = cubeCamera.orthoLeft = -1.5;
      var light = new BABYLON.HemisphericLight("viewCubeLight", new BABYLON.Vector3(0.3, -0.5, 1), cubeScene);
      light.specular = BABYLON.Color3.Black();
      light.groundColor = new BABYLON.Color3(0.6, 0.6, 0.6);

      var hoverColor; // set with the other colors of the cube by setCubeDarkMode

      function drawLabel(texture, text, faceColor, textColor) {
         var context = texture.getContext();
         context.fillStyle = faceColor;
         context.fillRect(0, 0, 256, 256);
         context.fillStyle = textColor;
         context.font = "bold " + (text.length > 5 ? 44 : 54) + "px system-ui, sans-serif";
         context.textAlign = "center";
         context.textBaseline = "middle";
         context.fillText(text, 128, 132);
         texture.update();
      }

      var regions = [];
      [-1, 0, 1].forEach(function (x) { [-1, 0, 1].forEach(function (y) { [-1, 0, 1].forEach(function (z) {
         if (!x && !y && !z) return;
         var d = [x, y, z], key = d.join(","), region = viewCubeRegion(d), label = FACE_LABELS[key];
         // Text frame of the faces seen from outside: z axis up, or y axis up for the top and bottom faces
         var up = z ? [0, z, 0] : [0, 0, 1], right = cross([-x, -y, -z], up);
         var positions = [], normals = [], indices = [], uvs = [];
         region.points.forEach(function (p) {
            positions.push(p[0], p[1], p[2]);
            normals.push(region.normal[0], region.normal[1], region.normal[2]);
            uvs.push((dot(p, right) / CHAMFER_FLAT + 1) / 2, (dot(p, up) / CHAMFER_FLAT + 1) / 2);
         });
         for (var i = 1; i < region.points.length - 1; i++) indices.push(0, i, i + 1);
         var mesh = new BABYLON.Mesh("viewCube " + key, cubeScene);
         var vertexData = new BABYLON.VertexData();
         vertexData.positions = positions;
         vertexData.normals = normals;
         vertexData.indices = indices;
         vertexData.uvs = uvs;
         vertexData.applyToMesh(mesh);
         var material = new BABYLON.StandardMaterial("viewCube " + key, cubeScene);
         if (label) {
            material.diffuseTexture = new BABYLON.DynamicTexture("viewCube " + key + "Texture", 256, cubeScene, true);
         }
         material.backFaceCulling = false;
         material.specularColor = BABYLON.Color3.Black();
         mesh.material = material;
         mesh.enableEdgesRendering(0.99);
         mesh.edgesWidth = 1.5;
         mesh.metadata = {direction: new BABYLON.Vector3(x, y, z), label: label};
         regions.push(mesh);
      }); }); });

      var hovered = null;
      function setHovered(mesh) {
         if (mesh === hovered) return;
         if (hovered) hovered.material.emissiveColor = BABYLON.Color3.Black();
         hovered = mesh;
         if (hovered) hovered.material.emissiveColor = hoverColor;
      }

      function setCubeDarkMode(dark) {
         setHovered(null);
         hoverColor = BABYLON.Color3.FromHexString(dark ? "#6ea0ff" : "#2f6fde").scale(0.6);
         regions.forEach(function (mesh) {
            if (mesh.metadata.label) {
               drawLabel(mesh.material.diffuseTexture, mesh.metadata.label,
                         dark ? "#3a3e45" : "#eef0f3", dark ? "#e6e8eb" : "#1f2328");
            } else {
               mesh.material.diffuseColor = BABYLON.Color3.FromHexString(dark ? "#2c2f35" : "#cfd4dc");
            }
            mesh.edgesColor = dark ? new BABYLON.Color4(0.6, 0.63, 0.68, 1)
                                   : new BABYLON.Color4(0.45, 0.48, 0.53, 1);
         });
      }

      function pickRegion(e) {
         var pick = cubeScene.pick(e.offsetX, e.offsetY);
         return pick && pick.hit ? pick.pickedMesh : null;
      }

      var drag = null;
      cubeCanvas.addEventListener("pointerdown", function (e) {
         if (e.button !== 0) return;
         drag = {x: e.clientX, y: e.clientY, moved: false};
         cubeCanvas.setPointerCapture(e.pointerId);
      });
      cubeCanvas.addEventListener("pointermove", function (e) {
         if (!drag) { setHovered(pickRegion(e)); return; }
         var dx = e.clientX - drag.x, dy = e.clientY - drag.y;
         if (!drag.moved && Math.abs(dx) + Math.abs(dy) < 4) return;
         drag = {x: e.clientX, y: e.clientY, moved: true};
         stopViewAnimation();
         if (cameraMode === "orbit") {
            camera.alpha -= 0.01 * dx;
            camera.beta -= 0.01 * dy;
         } else {
            lookAround(-dx, -dy);
         }
         setHovered(null);
      });
      cubeCanvas.addEventListener("pointerup", function (e) {
         if (!drag) return;
         var moved = drag.moved;
         drag = null;
         var mesh = moved ? null : pickRegion(e);
         if (!mesh) return;
         var direction = mesh.metadata.direction.clone();
         // Top and bottom views slightly turned toward the front, so that the y axis is up on the screen
         if (!direction.x && !direction.y) direction.y = -1e-3;
         setView(direction);
      });
      cubeCanvas.addEventListener("pointerleave", function () { if (!drag) setHovered(null); });

      cubeScene.onBeforeRenderObservable.add(function () {
         if (cameraMode === "orbit") {
            cubeCamera.alpha = camera.alpha;
            cubeCamera.beta = camera.beta;
         } else {
            cubeCamera.setPosition(lookDirection().scale(-10));
         }
      });
      cubeEngine.runRenderLoop(function () { cubeScene.render(); });
      return {canvas: cubeCanvas, engine: cubeEngine, scene: cubeScene, regions: regions, setDarkMode: setCubeDarkMode};
   }

   var edgesShown = true;
   function toggleEdges() {
      edgesShown = !edgesShown;
      scene.meshes.forEach(function (m) { if (m.edgesRenderer) m.edgesRenderer.isEnabled = edgesShown; });
      return edgesShown;
   }

   var wireframe = false;
   function toggleWireframe() {
      wireframe = !wireframe;
      ctx.meshes.forEach(function (mesh) {
         [mesh].concat(mesh.getChildMeshes(false)).forEach(function (m) {
            if (m.material) m.material.wireframe = wireframe;
         });
      });
      return wireframe;
   }

   // Colors of the page (css variables), of the 3D view background, of the orbit pivot and of the view cube. The
   // dark background is lighter than the panel, so that the dark parts and their black edges stand out from it.
   var darkMode = false;
   function setDarkMode(on) {
      darkMode = on;
      document.body.classList.toggle("d3d-dark", on);
      scene.clearColor = on ? new BABYLON.Color4(0.2, 0.215, 0.24, 1) : new BABYLON.Color4(0.9, 0.9, 0.9, 0.9);
      pivotMaterial.emissiveColor = BABYLON.Color3.FromHexString(on ? "#6ea0ff" : "#2f6fde");
      pivotMarker.outlineColor = on ? BABYLON.Color3.Black() : BABYLON.Color3.White();
      viewCube.setDarkMode(on);
      darkButton.classList.toggle("d3d-active", on);
   }

   function toggleDarkMode() {
      setDarkMode(!darkMode);
      return darkMode;
   }

   function toggleAxes() {
      if (!ctx.axes) return false;
      var enabled = !ctx.axes.isEnabled();
      ctx.axes.setEnabled(enabled);
      return enabled;
   }

   function togglePanel() {
      var hidden = document.body.classList.toggle("d3d-panel-hidden");
      ctx.engine.resize();
      return !hidden;
   }

   function toggleInspector() {
      if (scene.debugLayer.isVisible()) {
         scene.debugLayer.hide();
         return false;
      }
      scene.debugLayer.show({embedMode: true});
      return true;
   }

   // ---------------------------------------------------------------- properties of the selection
   function renderProps() {
      props.textContent = "";
      if (!selection.length) { props.hidden = true; return; }
      props.hidden = false;
      var nodesSel = selection.slice(), single = nodesSel.length === 1;
      var name = single ? nodesSel[0].name : nodesSel.length + " selected nodes";
      props.appendChild(el("div", {"class": "d3d-prop-name", title: name}, name));
      var info = single ? [nodesSel[0].type] : [];
      var meshes = [];
      nodesSel.forEach(function (n) {
         geometryMeshes(n).forEach(function (m) { if (meshes.indexOf(m) < 0) meshes.push(m); });
      });
      var triangles = meshes.reduce(function (sum, m) { return sum + m.getTotalIndices() / 3; }, 0);
      if (triangles) info.push(triangles + " triangles");
      var box = boundingBox(nodesSel, false);
      if (box) {
         var size = box.max.subtract(box.min);
         info.push("size " + [size.x, size.y, size.z].map(function (v) { return +v.toPrecision(4); }).join(" × "));
      }
      props.appendChild(el("div", {"class": "d3d-prop-info"}, info.join(" · ")));

      if (meshes.length && meshes[0].material) {
         var alphaLabel = el("label");
         alphaLabel.appendChild(el("span", {}, "Opacity"));
         var slider = el("input", {type: "range", min: "0.05", max: "1", step: "0.05"});
         slider.value = meshes[0].material.alpha;
         var value = el("output", {}, Math.round(slider.value * 100) + "%");
         slider.addEventListener("input", function () {
            nodesSel.forEach(function (n) { setAlpha(n, parseFloat(slider.value)); });
            value.textContent = Math.round(slider.value * 100) + "%";
         });
         alphaLabel.appendChild(slider);
         alphaLabel.appendChild(value);
         props.appendChild(alphaLabel);

         var colorLabel = el("label");
         colorLabel.appendChild(el("span", {}, "Color"));
         var picker = el("input", {type: "color"});
         picker.value = meshes[0].material.diffuseColor.toHexString().toLowerCase();
         picker.addEventListener("input", function () {
            nodesSel.forEach(function (n) { setColor(n, picker.value); });
         });
         colorLabel.appendChild(picker);
         props.appendChild(colorLabel);
      }

      var buttons = el("div", {"class": "d3d-buttons"});
      function button(text, title, action) {
         var b = el("button", {type: "button", title: title}, text);
         // Blurred once clicked, so that the Space key toggles the visibility instead of clicking it again
         b.addEventListener("click", function () { b.blur(); action(); });
         buttons.appendChild(b);
      }
      var visible = nodesSel.some(isShown);
      button("Focus", "Zoom on the selection (F)", function () { focus(nodesSel); });
      button(visible ? "Hide" : "Show", "Show / hide the selection (Space or H)",
             function () { toggleVisible(nodesSel); });
      button("Isolate", "Show only the selection (I)", function () { isolate(nodesSel); });
      button("Reset", "Restore the original color and opacity",
             function () { nodesSel.forEach(resetAppearance); renderProps(); });
      props.appendChild(buttons);
   }

   // ---------------------------------------------------------------- filter
   function applyFilter() {
      var query = search.value.trim().toLowerCase();
      function mark(node) {
         var childMatch = false;
         node.children.forEach(function (c) { if (mark(c)) childMatch = true; });
         var match = !query || node.name.toLowerCase().indexOf(query) >= 0;
         node.filteredOut = !(match || childMatch);
         if (query && childMatch) node.expanded = true;
         return !node.filteredOut;
      }
      mark(root);
      root.filteredOut = false;
      renderTree();
   }
   search.addEventListener("input", applyFilter);

   // ---------------------------------------------------------------- toolbar
   var corner = el("div", {id: "d3d-corner"});
   var toolbar = el("div", {id: "d3d-toolbar"});
   corner.appendChild(toolbar);
   function toolButton(text, title, action, active) {
      var b = el("button", {type: "button", title: title}, text);
      if (active !== undefined) b.classList.toggle("d3d-active", active);
      b.addEventListener("click", function () {
         // Blurred once clicked, so that the Space key toggles the visibility instead of clicking it again
         b.blur();
         var state = action();
         if (active !== undefined) b.classList.toggle("d3d-active", state);
      });
      toolbar.appendChild(b);
      return b;
   }
   var treeButton = toolButton("Tree", "Show / hide the scene tree (T)", togglePanel, true);
   toolButton("Fit", "Fit the whole model (F without selection)", function () { focus(root); });
   toolButton("Show all", "Show all nodes (A)", showAll);
   var perspectiveButton = toolButton("Perspective", "Perspective / orthographic projection (P)",
                                      togglePerspective, false);
   var orbitButton = toolButton("Orbit at cursor",
                                "Orbit around the point under the cursor, or around the center of the view (O)",
                                toggleOrbitAtCursor, true);
   toolbar.appendChild(el("span", {"class": "d3d-sep"}));
   var cameraButtons = {
      orbit: toolButton("Orbit", "Orbit camera, turning around the model (C: next camera)",
                        function () { setCameraMode("orbit"); }),
      free: toolButton("Free", "Free camera, flying through the model (C: next camera)",
                       function () { setCameraMode("free"); }),
      pedestrian: toolButton("Pedestrian", "Pedestrian camera, walking on the model (C: next camera)",
                             function () { setCameraMode("pedestrian"); })
   };
   var collisionsButton = toolButton("Collisions",
                                     "Free and pedestrian cameras stopped by the surfaces of the model, or crossing "
                                     + "them (K)", toggleCollisions, true);
   toolbar.appendChild(el("span", {"class": "d3d-sep"}));
   var edgesButton = toolButton("Edges", "Show / hide the edges (E)", toggleEdges, true);
   var wireframeButton = toolButton("Wireframe", "Wireframe display (W)", toggleWireframe, false);
   toolButton("Axes", "Show / hide the axes", toggleAxes, true);
   var darkButton = toolButton("Dark", "Dark / light mode (N)", toggleDarkMode, false);
   var inspectorButton = toolButton("Inspector", "Babylonjs inspector, for debugging", toggleInspector, false);
   document.body.appendChild(corner);
   var viewCube = createViewCube(corner);
   setDarkMode(!!data.dark_mode);
   var help = el("div", {id: "d3d-help"});
   document.body.appendChild(help);
   var HELP = {
      orbit: "Click: select · Ctrl+click: multiple selection · double click: focus · F focus · Space/H show/hide · " +
             "I isolate · A show all · P perspective · O orbit at cursor · C camera · Esc deselect",
      free: "Drag: look around · W A S D / arrows: move · E Q: up / down · wheel: forward / backward · " +
            "Shift: faster · K collisions · click: select · F: back to orbit · C camera · Esc deselect",
      pedestrian: "Drag: look around · W A S D / arrows: walk · Shift: run · K collisions · click: select · " +
                  "F: back to orbit · C camera · Esc deselect"
   };
   function updateCameraUi() {
      Object.keys(cameraButtons).forEach(function (mode) {
         cameraButtons[mode].classList.toggle("d3d-active", mode === cameraMode);
      });
      // The projection and the orbit pivot only apply to the orbit camera
      perspectiveButton.disabled = orbitButton.disabled = cameraMode !== "orbit";
      collisionsButton.disabled = cameraMode === "orbit";
      help.textContent = HELP[cameraMode];
   }
   updateCameraUi();

   // ---------------------------------------------------------------- picking and keyboard
   function pickedNode(pick) {
      if (!pick || !pick.hit || !pick.pickedMesh) return null;
      return meshToNode.get(pick.pickedMesh.uniqueId) || null;
   }

   // Orbit with the left button, Ctrl + left button panning the view
   scene.onPointerObservable.add(function (info) {
      if (info.type === BABYLON.PointerEventTypes.POINTERUP) endOrbit();
      else if (cameraMode === "orbit" && info.event.button === 0 && !info.event.ctrlKey && !info.event.metaKey) {
         startOrbit();
      }
   }, BABYLON.PointerEventTypes.POINTERDOWN | BABYLON.PointerEventTypes.POINTERUP);

   scene.onPointerObservable.add(function (info) {
      if (info.event.button !== 0) return;
      var node = pickedNode(info.pickInfo);
      if (info.type === BABYLON.PointerEventTypes.POINTERTAP) {
         var additive = info.event.ctrlKey || info.event.metaKey;
         // Ctrl click in the void keeps the selection
         if (node || !additive) select(node, additive);
      } else if (info.type === BABYLON.PointerEventTypes.POINTERDOUBLETAP && node && cameraMode === "orbit") {
         focus(node);
      }
   }, BABYLON.PointerEventTypes.POINTERTAP | BABYLON.PointerEventTypes.POINTERDOUBLETAP);

   document.addEventListener("keydown", function (e) {
      if (e.target.tagName === "INPUT" || e.ctrlKey || e.metaKey || e.altKey) return;
      running = e.shiftKey;
      // Physical keys moving the free and pedestrian cameras, whatever the keyboard layout
      if (cameraMode !== "orbit" && MOVE_KEYS[e.code] && (cameraMode === "free" || MOVE_KEYS[e.code][2] === 0)) {
         pressedKeys.add(e.code);
         e.preventDefault();
         return;
      }
      var key = e.key.toLowerCase();
      if (key === "escape") select(null);
      else if (key === "f") focus(selection);
      else if ((key === " " || key === "h") && selection.length) toggleVisible(selection);
      else if (key === "i" && selection.length) isolate(selection);
      else if (key === "a") showAll();
      else if (key === "t") treeButton.click();
      else if (key === "e") edgesButton.click();
      else if (key === "w") wireframeButton.click();
      else if (key === "p") perspectiveButton.click();
      else if (key === "o") orbitButton.click();
      else if (key === "c") nextCameraMode();
      else if (key === "k") collisionsButton.click();
      else if (key === "n") darkButton.click();
      else return;
      e.preventDefault();
   });

   renderTree();
   ctx.engine.resize();
   focus(root);
   if (data.debug) {
      toggleInspector();
      inspectorButton.classList.add("d3d-active");
   }

   return {root: root, nodes: nodes, select: select, selection: function () { return selection.slice(); },
           setVisible: setVisible, toggleVisible: toggleVisible, setAlpha: setAlpha,
           setColor: setColor, isolate: isolate, focus: focus, setView: setView,
           setOrthographic: setOrthographic, setDarkMode: setDarkMode, setCameraMode: setCameraMode,
           toggleCollisions: toggleCollisions,
           cameraMode: function () { return cameraMode; }, viewCube: viewCube};
}
