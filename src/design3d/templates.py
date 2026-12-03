"""
design3d to babylonjs templates.
"""

import os
from string import Template

# Version of babylonjs loaded from the CDN, pinned to the version of the embedded assets/js/babylon.js: the pages
# behave the same with or without the CDN, and a new babylonjs release cannot break the pages already published
BABYLONJS_VERSION = "9.38.1"

BABYLON_UNPACKER_CDN_HEADER = """
<!doctype html>
<html>
<head>
   <meta charset="utf-8">
   <title>design3d: $title</title>
   <meta name="description" content="$title: interactive 3D view of a model built in Python with design3d">
   <meta property="og:title" content="design3d: $title">
   <meta property="og:description" content="Interactive 3D view of a model built in Python with design3d">
   <meta property="og:type" content="website">
   <style>
      html, body {
         overflow: hidden;
         width: 100%;
         height: 100%;
         margin: 0;
         padding: 0;
      }
      #renderCanvas {
         width: 100%;
         height: 100%;
         touch-action: none;
      }
   </style>
      <script src="https://cdn.babylonjs.com/v$babylonjs_version/babylon.js"></script>
      <script src="https://cdn.babylonjs.com/v$babylonjs_version/gui/babylon.gui.min.js"></script>
</head>
"""

BABYLON_UNPACKER_EMBEDDED_HEADER = """
<!doctype html>
<html>
<head>
   <meta charset="utf-8">
   <title>design3d: $title</title>
   <meta name="description" content="$title: interactive 3D view of a model built in Python with design3d">
   <meta property="og:title" content="design3d: $title">
   <meta property="og:description" content="Interactive 3D view of a model built in Python with design3d">
   <meta property="og:type" content="website">
   <style>
      html, body {
         overflow: hidden;
         width: 100%;
         height: 100%;
         margin: 0;
         padding: 0;
      }
      #renderCanvas {
         width: 100%;
         height: 100%;
         touch-action: none;
      }
   </style>
   <script>
   """

base_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "assets/js/"))
css_path = os.path.abspath(os.path.join(os.path.dirname(__file__), "assets/css/"))


def _read_asset(path: str) -> str:
    """Read an asset to inline it in a Template, escaping the $ of Template placeholders."""
    with open(path, encoding="utf-8") as file:
        return file.read().replace("$", "$$")


# Scene tree panel and tools of the viewer, inlined in the pages
VIEWER_STYLE = "<style>\n" + _read_asset(os.path.join(css_path, "viewer.css")) + "</style>\n"
VIEWER_SCRIPT = '<script type="text/javascript">\n' + _read_asset(os.path.join(base_path, "viewer.js")) + "</script>\n"


BABYLON_UNPACKER_EMBEDDED_HEADER += _read_asset(os.path.join(base_path, "babylon.js"))


BABYLON_UNPACKER_EMBEDDED_HEADER += """
      </script>
</head>
"""

BABYLON_UNPACKER_EMBEDDED_HEADER = Template(
    BABYLON_UNPACKER_EMBEDDED_HEADER.replace("</head>", VIEWER_STYLE + "</head>")
)


BABYLON_UNPACKER_BODY_TEMPLATE = """
<body>
   <canvas id="renderCanvas"></canvas>
   VIEWER_SCRIPT
   <script type="text/javascript">
      // Get the canvas element from our HTML below
      var canvas = document.querySelector("#renderCanvas");
      // Load the BABYLON 3D engine
      var engine = new BABYLON.Engine(canvas, true);

      var babylon_data = $babylon_data;
      var max_length = babylon_data['max_length'];

      // -------------------------------------------------------------
      // Here begins a function that we will 'call' just after it's built
      var createScene = function () {
        // This creates a basic Babylon Scene object (non-mesh)
        var scene = new BABYLON.Scene(engine);
        scene.useRightHandedSystem = true;
        if (babylon_data['dark_mode'] == 0) {
            scene.clearColor = new BABYLON.Color4(.9, .9, .9, .9);
        }
      	var camera = new BABYLON.ArcRotateCamera("ArcRotateCamera",
                                              0.785, 0.785, 1.5*babylon_data['max_length'],
                                              new BABYLON.Vector3(babylon_data['center'][0],
                                                                  babylon_data['center'][1],
                                                                  babylon_data['center'][2]), scene);
      	camera.wheelPrecision=100./babylon_data['max_length']
      	camera.pinchPrecision=100./babylon_data['max_length']
      	camera.panningSensibility=800./babylon_data['max_length'];
      	camera.minZ=0.01*babylon_data['max_length'];
      	camera.attachControl(canvas);
      	camera.inertia = 0;
      	camera.panningInertia = 0;
      	// Orthographic projection set by the viewer script, with a toggle to perspective
      	camera.upVector = new BABYLON.Vector3(0, 0, 1);
      	camera.lowerBetaLimit = null;
        camera.upperBetaLimit = null;
        camera.checkCollisions = false;
        camera.lowerRadiusLimit = 0.01*babylon_data['max_length'];
        scene.lastEdgewidthUpdate = Date.now();


        //camera.onViewMatrixChangedObservable.add(() => {
        //    if ((Date.now() - scene.lastEdgewidthUpdate) > 1000){
        //        scene.lastEdgewidthUpdate = Date.now();
        //        for (mesh of scene.meshes){
        //            var dist = BABYLON.Vector3.Distance(camera.position, mesh.position);
        //            mesh.edgesWidth = dist*0.1;
        //        }
        //    }
        // })

      	var light1 = new BABYLON.HemisphericLight("light1", new BABYLON.Vector3(-1, -1, -1), scene);
      	light1.intensity=0.5;
      	light1.specular = new BABYLON.Color3(0, 0, 0);

        var light2 = new BABYLON.PointLight("light2", new BABYLON.Vector3(0, 0, 0), scene);
        light2.specular = new BABYLON.Color3(0, 0, 0);
        light2.intensity = 0.3;
        light2.parent = camera;

        var light3 = new BABYLON.HemisphericLight("light3", new BABYLON.Vector3(1, 1, 1), scene);
        light3.specular = new BABYLON.Color3(0, 0, 0);
        light3.intensity = 0.50;


        var showAxis = function (size) {
            var axes = new BABYLON.TransformNode("axes", scene);
            var makeTextPlane = function (text, color, size) {
                var dynamicTexture = new BABYLON.DynamicTexture("DynamicTexture", 50, scene, true);
                dynamicTexture.hasAlpha = true;
                dynamicTexture.drawText(text, 5, 40, "bold 36px Arial", color, "transparent", true);
                var plane = BABYLON.Mesh.CreatePlane("TextPlane", size, scene, true);
                plane.material = new BABYLON.StandardMaterial("TextPlaneMaterial", scene);
                plane.material.backFaceCulling = false;
                plane.material.specularColor = new BABYLON.Color3(0, 0, 0);
                plane.material.diffuseTexture = dynamicTexture;
                return plane;
            };
            var axisX = BABYLON.Mesh.CreateLines("axisX", [
                BABYLON.Vector3.Zero(), new BABYLON.Vector3(size, 0, 0),
                new BABYLON.Vector3(size * 0.95, 0.05 * size, 0),
                new BABYLON.Vector3(size, 0, 0), new BABYLON.Vector3(size * 0.95, -0.05 * size, 0)
            ], scene);
            axisX.color = new BABYLON.Color3(1, 0, 0);
            var xChar = makeTextPlane("X", "red", size / 10);
            xChar.position = new BABYLON.Vector3(0.9 * size, -0.05 * size, 0);
            var axisY = BABYLON.Mesh.CreateLines("axisY", [
                BABYLON.Vector3.Zero(), new BABYLON.Vector3(0, size, 0),
                new BABYLON.Vector3(-0.05 * size, size * 0.95, 0),
                new BABYLON.Vector3(0, size, 0), new BABYLON.Vector3(0.05 * size, size * 0.95, 0)
            ], scene);
            axisY.color = new BABYLON.Color3(0, 1, 0);
            var yChar = makeTextPlane("Y", "green", size / 10);
            yChar.position = new BABYLON.Vector3(0, 0.9 * size, -0.05 * size);
            var axisZ = BABYLON.Mesh.CreateLines("axisZ", [
                BABYLON.Vector3.Zero(), new BABYLON.Vector3(0, 0, size),
                new BABYLON.Vector3(0, -0.05 * size, size * 0.95),
                new BABYLON.Vector3(0, 0, size), new BABYLON.Vector3(0, 0.05 * size, size * 0.95)
            ], scene);
            axisZ.color = new BABYLON.Color3(0, 0, 1);
            var zChar = makeTextPlane("Z", "blue", size / 10);
            zChar.position = new BABYLON.Vector3(0, 0.05 * size, 0.9 * size);
            for (let axis_mesh of [axisX, xChar, axisY, yChar, axisZ, zChar]) {
                axis_mesh.parent = axes;
                axis_mesh.isPickable = false;
            }
            return axes;
        };

        var axes = showAxis(1);


        var meshes = [];
        for (let mesh_data of babylon_data['meshes']){
                var mesh = new BABYLON.Mesh(mesh_data['name'], scene);
                meshes.push(mesh);
                if ('primitives_meshes' in mesh_data) {
                    for (let prim_mesh_data of mesh_data['primitives_meshes']){
                        var child_mesh = new BABYLON.Mesh(prim_mesh_data['name'], scene);
                        var normals = [];
                        var vertexData = new BABYLON.VertexData();
                        BABYLON.VertexData.ComputeNormals(prim_mesh_data['positions'], prim_mesh_data['indices'],
                                                          normals);
                        vertexData.positions = prim_mesh_data['positions'];
                        vertexData.indices = prim_mesh_data['indices'];
                        vertexData.normals = normals;
                        vertexData.applyToMesh(child_mesh);
                        child_mesh.enableEdgesRendering(0.05);
                        child_mesh.edgesWidth = max_length*0.025;
                        if ('edges_color' in prim_mesh_data) {
                                child_mesh.edgesColor = new BABYLON.Color4(prim_mesh_data['edges_color'][0],
                                                                     prim_mesh_data['edges_color'][1],
                                                                     prim_mesh_data['edges_color'][2],
                                                                     prim_mesh_data['alpha']);
                                }
                        else {child_mesh.edgesColor = new BABYLON.Color4(0, 0, 0, 0.6)};
                        var mat = new BABYLON.StandardMaterial("material", scene);
                        // mat.diffuseColor = BABYLON.Color3.Green();
                        // mat.specularColor = new BABYLON.Color3(0.5, 0.6, 0.87);
                        // mat.emissiveColor = new BABYLON.Color3(1, 1, 1);
                        // mat.ambientColor = new BABYLON.Color3(0.23, 0.98, 0.53);
                        mat.backFaceCulling = false;
                        mat.twoSidedLighting = true;
                        child_mesh.material = mat;
                        mat.diffuseColor = new BABYLON.Color3(prim_mesh_data['color'][0],
                                                              prim_mesh_data['color'][1],
                                                              prim_mesh_data['color'][2]);
                        mat.alpha = prim_mesh_data['alpha'];
                        child_mesh.parent = mesh
                    }

                }
                else{
                    var normals = [];
                    var vertexData = new BABYLON.VertexData();
                    BABYLON.VertexData.ComputeNormals(mesh_data['positions'], mesh_data['indices'], normals);

                    vertexData.positions = mesh_data['positions'];
                    vertexData.indices = mesh_data['indices'];
                    vertexData.normals = normals;
                    vertexData.applyToMesh(mesh);
                    mesh.enableEdgesRendering(0.05);
                    mesh.edgesWidth = max_length*0.025;
                    if ('edges_color' in mesh_data) {
                            mesh.edgesColor = new BABYLON.Color4(mesh_data['edges_color'][0],
                                                                 mesh_data['edges_color'][1],
                                                                 mesh_data['edges_color'][2],
                                                                 mesh_data['alpha']);
                            }
                    else {mesh.edgesColor = new BABYLON.Color4(0, 0, 0, 0.6)};
                    var mat = new BABYLON.StandardMaterial("material", scene);
                    // mat.diffuseColor = BABYLON.Color3.Green();
                    // mat.specularColor = new BABYLON.Color3(0.5, 0.6, 0.87);
                    // mat.emissiveColor = new BABYLON.Color3(1, 1, 1);
                    // mat.ambientColor = new BABYLON.Color3(0.23, 0.98, 0.53);
                    mat.backFaceCulling = false;
                    mat.twoSidedLighting = true;
                    mesh.material = mat;
                    mat.diffuseColor = new BABYLON.Color3(mesh_data['color'][0],
                                                          mesh_data['color'][1],
                                                          mesh_data['color'][2]);
                    mat.alpha = mesh_data['alpha'];
                    }

                }

        var list_lines = [];
        if ('lines' in babylon_data){
            for (let line_data of babylon_data['lines']){
                    var path = [];
                    for (let point of line_data['points']){
                            var x = point[0];
                            var y = point[1];
                            var z = point[2];
                            path.push(new BABYLON.Vector3(x, y, z));
                            }
                    var options = {
                        points: path, //vec3 array,
                        updatable: true
                        }
                    let lines = BABYLON.MeshBuilder.CreateLines("lines", options, scene);
                    lines.color = new BABYLON.Color3(line_data['color'][0],
                                                            line_data['color'][1],
                                                            line_data['color'][2])
                    list_lines.push(lines)
                    }
        }


        if (babylon_data['steps']){



          var n_primitives = babylon_data['meshes'].length;
          var n_steps = babylon_data['steps'].length;

          var advancedTexture = BABYLON.GUI.AdvancedDynamicTexture.CreateFullscreenUI("UI");
          var animation_stopped = false;

          var buttonHeightInPixels = 50;
          var buttonWidthInPixels = 150;

          // Set container and its size and position
          let heightInPixels = buttonHeightInPixels*7;
          let widthInPixels = buttonWidthInPixels;


          var buttonsContainer = new BABYLON.GUI.StackPanel("buttons_panel");
          buttonsContainer.background = "#263238";
          buttonsContainer.color = "white";
          buttonsContainer.height = ""+heightInPixels+"px";
          buttonsContainer.width = ""+widthInPixels+"px";
          // Anchored to the top left corner: the canvas is resized when the scene tree panel is shown
          buttonsContainer.horizontalAlignment = BABYLON.GUI.Control.HORIZONTAL_ALIGNMENT_LEFT;
          buttonsContainer.verticalAlignment = BABYLON.GUI.Control.VERTICAL_ALIGNMENT_TOP;

          var step_number_label = new BABYLON.GUI.TextBlock();
          step_number_label.text = "Step n°1/"+n_steps;
          step_number_label.width = ""+buttonWidthInPixels+"px";
          step_number_label.height = ""+buttonHeightInPixels+"px";
          buttonsContainer.addControl(step_number_label);


          var start_stop_button = BABYLON.GUI.Button.CreateSimpleButton("animation", "Stop/Resume animation");
          start_stop_button.width = ""+buttonWidthInPixels+"px";
          start_stop_button.height = ""+buttonHeightInPixels+"px";
          start_stop_button.onPointerUpObservable.add(function(){animation_stopped = !animation_stopped});
          buttonsContainer.addControl(start_stop_button);

          var first_step_button = BABYLON.GUI.Button.CreateSimpleButton("animation", "First step");
          first_step_button.width = ""+buttonWidthInPixels+"px";
          first_step_button.height = ""+buttonHeightInPixels+"px";
          first_step_button.onPointerUpObservable.add(function(){
            animation_stopped=true; iframe=0; showStep(Math.floor(0))});
          buttonsContainer.addControl(first_step_button);

          var previous_step_button = BABYLON.GUI.Button.CreateSimpleButton("animation", "Previous step");
          previous_step_button.width = ""+buttonWidthInPixels+"px";
          previous_step_button.height = ""+buttonHeightInPixels+"px";
          previous_step_button.onPointerUpObservable.add(function(){
            animation_stopped=true; iframe-=10; showStep(Math.floor(iframe/10))});
          buttonsContainer.addControl(previous_step_button);

          var next_step_button = BABYLON.GUI.Button.CreateSimpleButton("animation", "Next step");
          next_step_button.width = ""+buttonWidthInPixels+"px";
          next_step_button.height = ""+buttonHeightInPixels+"px";
            next_step_button.onPointerUpObservable.add(function(){
          animation_stopped=true; iframe+=10; showStep(Math.floor(iframe/10))});
          buttonsContainer.addControl(next_step_button);

          var last_step_button = BABYLON.GUI.Button.CreateSimpleButton("animation", "Last step");
          last_step_button.width = ""+buttonWidthInPixels+"px";
          last_step_button.height = ""+buttonHeightInPixels+"px";
          last_step_button.onPointerUpObservable.add(function(){
            animation_stopped=true; iframe=10*(n_steps-1); showStep(Math.floor(iframe/10))});
          buttonsContainer.addControl(last_step_button);

          var step_label = new BABYLON.GUI.TextBlock();
          step_label.text = "Label";
          step_label.width = ""+buttonWidthInPixels+"px";
          step_label.height = ""+buttonHeightInPixels+"px";
          buttonsContainer.addControl(step_label);

          advancedTexture.addControl(buttonsContainer);


          var showStep = function (istep){
            // Parts position update
            step_number_label.text = "Step n°"+(istep+1)+"/"+n_steps;
            for(let iprimitive=0; iprimitive<n_primitives; iprimitive++){
                mesh = meshes[iprimitive];
                mesh.position = new BABYLON.Vector3(babylon_data['steps'][istep][iprimitive]['position'][0],
                                                    babylon_data['steps'][istep][iprimitive]['position'][1],
                                                    babylon_data['steps'][istep][iprimitive]['position'][2]);


                mesh.rotation = BABYLON.Vector3.RotationFromAxis(
                  new BABYLON.Vector3(babylon_data['steps'][istep][iprimitive]['orientations'][0][0],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][0][1],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][0][2]),
                  new BABYLON.Vector3(babylon_data['steps'][istep][iprimitive]['orientations'][1][0],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][1][1],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][1][2]),
                  new BABYLON.Vector3(babylon_data['steps'][istep][iprimitive]['orientations'][2][0],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][2][1],
                                      babylon_data['steps'][istep][iprimitive]['orientations'][2][2]));
            }

            if ('label' in babylon_data['steps'][istep]){
              step_label.text = babylon_data['steps'][istep]['label'];
            }
            else{
              step_label.text = "";
            }

          }

        var iframe = 0;

        scene.registerBeforeRender(function () {
                  if (!animation_stopped){
                    if (iframe % 10 == 0){
                      var istep = iframe / 10;

                      showStep(istep);


                    }
                    iframe++;
                    iframe = iframe % (n_steps*10);
                  }

          });
          }


        scene.d3d = {meshes: meshes, lines: list_lines, axes: axes, camera: camera};
    	return scene;	  };

      var scene = createScene();

      // Register a render loop to repeatedly render the scene
      engine.runRenderLoop(function () {
         scene.render();
      });
      // Watch for browser/canvas resize events
      window.addEventListener("resize", function () {
         engine.resize();
      });

      // Scene tree panel and tools, replacing the babylonjs inspector (still available from the toolbar)
      var viewer = design3dViewer({scene: scene, engine: engine, canvas: canvas, data: babylon_data,
                                   camera: scene.d3d.camera, meshes: scene.d3d.meshes, lines: scene.d3d.lines,
                                   axes: scene.d3d.axes});

   </script>
</body>

</html>

"""

BABYLON_UNPACKER_CDN_HEADER = Template(
    BABYLON_UNPACKER_CDN_HEADER.replace("$babylonjs_version", BABYLONJS_VERSION).replace(
        "</head>", VIEWER_STYLE + "</head>"
    )
)
BABYLON_UNPACKER_BODY_TEMPLATE = Template(BABYLON_UNPACKER_BODY_TEMPLATE.replace("VIEWER_SCRIPT", VIEWER_SCRIPT))
