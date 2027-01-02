# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).


## v0.1.0 [Future]

### Added

- parts: library of standard parts, built from the dimension tables of their standards. `StandardPart` gives each
  part a designation, a detail level (envelope, simplified, detailed), a material giving its mass, and named
  interfaces. The parts designed by the user subclass `Part`, or give it their solid and their interfaces, to be
  assembled with the standard parts. A part is one solid in one material, and is a component of `core.Assembly` as the
  shells are
- parts.interfaces: typed interfaces (plane, cylinder, thread) and `check_compatibility`, telling whether two
  interfaces can mate and the joint they make (planar, cylindrical, helical), or why not (different thread sizes or
  pitches, two bores, a shaft larger than its bore)
- parts.mating: `MateSolver` collects the mates of the interfaces of parts and solves them at once for the placements
  of the parts (least squares on the poses). The solution gives a `core.Assembly` of the parts, the free degrees of
  freedom and the issues, such as a thread not fully engaged in a nut
- parts.bill_of_materials: parts and mass of an assembly, going through its sub-assemblies. The components without
  material are listed apart
- parts.materials: catalog of materials by standard designation or number (`get_material("S355J2")`,
  `get_material("1.4301")`): structural, engineering and stainless steels, grey and spheroidal graphite cast irons,
  wrought and cast aluminium alloys, copper and copper alloys. Each gives its density, its color, typical moduli and
  the minimum strengths of its standard with their condition
- parts.fasteners: `SocketHeadCapScrew`, the hexagon socket head cap screws of ISO 4762 from M1.6 to M36, created
  from their size and length or from their designation (`"M8 x 30 - 12.9"`), `HexagonNut` (ISO 4032) and
  `PlainWasher` (ISO 7089)
- parts.structures: steel profiles cut to length, with the radii of their standards and their mass by meter: `IProfile`
  (IPE, HEA and HEB of EN 10365), `ChannelProfile` (UPN), `EqualAngleProfile` (EN 10056-1), `SquareHollowProfile` and
  `CircularHollowProfile` (EN 10210-2), and `ReinforcingBar` (EN 10080)
- parts.fasteners: `HexagonHeadBolt`, the hexagon head bolts of ISO 4014 from M5 to M36. `HeadedScrew` is the base class
  shared with `SocketHeadCapScrew`
- parts.materials: reinforcing steel B500B, concretes from C20/25 to C50/60, softwood C24 and glued laminated timbers
  GL24h and GL28h, with `Material.compressive_strength`
- Scripts of the standard parts (`scripts/parts`): the screws, nuts, washers, steel profiles and reinforcing bars on a
  grid, one line per type, the sizes in increasing order along the line
- Website [design3d.app](https://design3d.app): the documentation and the interactive 3D views of the showcases,
  built and published by the CI on each push to master (`scripts/showcases/export_pages.py` exports the views)
- Website: sitemaps of the documentation and of the 3D views, robots.txt, and Open Graph tags for link previews.
  The home page of the documentation presents the showcases
- Website: visit statistics with GoatCounter (no cookies) on the documentation and the showcase pages
- Blog on the website (ABlog, posts in Markdown with MyST): how the substation and high-speed train showcases were
  designed with a coding agent, and the prompts to do it again
- babylonjs pages have a description and Open Graph tags for search engines and link previews, the name of the
  model being escaped as HTML in the head of the page
- fem_mesher: a finite element mesher written in Python, that replaces gmsh. Curves are meshed first, then faces in
  their parametric domain (triangle library), then closed shells with tetrahedra: a Delaunay tetrahedralization
  (scipy) conforming to the surface mesh, improved by smoothing, node optimization and flips of flat tetrahedra.
  Second order elements get their middle nodes on the curves and surfaces. Shells sharing faces get conformal meshes,
  and faces of all surface types, including singular points of cones and spheres, are meshed. The mesh is written
  in the gmsh .msh 4.1 format, readable by `GmshParser`. `VolumeModel.fem_mesher` gives the mesher of a model
- Loft primitive: a solid interpolating planar sections, each given by a 2D contour and a frame
- primitives3d.loft_faces: B-spline faces interpolating 3D wires (open or closed), to build open shells
- BSplineSurface3D.from_parametrized_points_interpolation: surface interpolation through points at imposed parameters
- primitives2d: parametric profiles `RoundedRectangle2D`, `RegularPolygon2D` and `Slot2D`, placed by a center and an
  angle. Copies and rigid transformations keep the class and its parameters
- primitives2d: `CirclesConvexHull2D`, the exact contour enveloping circles (arcs joined by their external
  tangents) for crank webs, connecting rods or levers. Its offset is the hull of the offset circles
- babylonjs viewer: a scene tree panel replaces the babylonjs inspector. It shows the hierarchy of the model
  (assemblies, compounds, shells and their faces when `merge_meshes=False`), with per-node visibility, opacity,
  color, focus and isolation, selection from the tree or by clicking in the 3D view, a name filter, standard views,
  edges, wireframe and axes toggles, and keyboard shortcuts. The inspector stays available from the toolbar, and is
  opened at startup with `debug=True`
- babylonjs viewer: orthographic projection by default, the perspective projection being available from the
  toolbar (P key), and a chamfered view cube in the top right corner replacing the standard view buttons: its faces,
  edges and corners align the view on 26 directions with a short animation, and dragging it orbits the camera
- babylonjs viewer: multiple selection with Ctrl+click (Cmd+click on macOS), in the 3D view and in the scene tree,
  and the Space key to show or hide the selected nodes. Focus, isolate, show / hide, opacity, color and reset apply
  to the whole selection
- babylonjs viewer: the camera orbits around the point of the model under the cursor, shown by a marker during the
  rotation, instead of the center of the view. The toolbar (O key) switches back to orbiting around the center of
  the view, also shown by the marker
- babylonjs viewer: free and pedestrian cameras besides the orbit camera, chosen from the toolbar (C key cycling
  through them). Both look around by dragging in the view and move with the W A S D keys (Z Q S D on an AZERTY
  keyboard) or the arrows, Shift going faster. The free camera flies through the model, E and Q moving it up and down.
  The pedestrian camera walks on the model at an eye height of 1.65 m, climbing steps up to 40 cm, falling from higher
  edges and stopped by walls; it starts on the ground beside the model, facing it, or from the free camera on the
  floor under it, which reaches a storey without stairs. Fit and F go back to the orbit camera. The collisions, on by
  default, stop both cameras before the surfaces of the model and make them slide along; switched off from the toolbar
  (K key), the cameras go through the parts, the pedestrian still walking on the ground
- babylonjs viewer: dark mode switched on and off from the toolbar (N key), `dark_mode=True` still opening the page in
  dark mode. Its background is now a neutral grey instead of purple
- `babylon_data` of volume models, assemblies and compounds has a `tree` entry describing the hierarchy of the
  primitives
- ExtrudedProfile: `draft_angle`, `inner_draft_angles` and `symmetric` options. A draft shrinks the section away
  from the sketch plane, with planar faces on line segments and conical faces on arcs. The holes take the draft
  angle by default, as for a molded part, or their own angles, for instance to keep the thickness of stamped walls.
  A symmetric extrusion spans half its length on each side of the sketch plane, which is the neutral plane of the
  draft
- Housing showcase (scripts/showcases/housing), first step: the buildable envelopes of small apartment buildings on
  three real plots, construction sites of OpenStreetMap given as the union of OSM ways (a suburb of detached houses in
  Bourg-la-Reine, a deep and narrow faubourg plot in Lyon 3e, a corner plot in Villeurbanne), with their streets
  (OpenStreetMap), their neighbour buildings and their heights (IGN BD TOPO) and the graphic heights of the PLU-H of
  Lyon. The sides of the plots (street frontages, lateral limits, rear limit) are found from the geometry, the rules of
  the zones are transcribed from the written regulations of the PLUi Vallée Sud Grand Paris and of the PLU-H of Lyon
  with the references of their articles, and the envelope cuts the plot into the bands along the streets and the back
  of the plot, shrinks them by the setbacks of their façade heights and crowns them with an attic or a mansard roof.
  A first estimate of the capacity of each plot follows (floor area, dwellings, social housing, parking spaces)
- Housing showcase, second step: the program of the developer (a mix of dwelling types, a market target of parking
  spaces per type) and the underground car park designed before the dwellings. Each design system proposes options,
  with their costs and their performances, for a global optimizer to make the synthesis: the car park proposes, for
  each kind of access (straight ramps perpendicular or parallel to the street, ramps of half-level flights with
  landings, curved ramps, car lifts), the layouts that no other one beats on their cost of construction and of
  operation, their spaces up to the market target, their cellars, the ground floor they take and the time to reach the spaces. The
  layouts are tried at each end of the frontages, on basements whose area leaves the open ground of the PLU and
  avoids its reserved locations, on one to three levels linked by scissor flights or by flights stacked under the
  first one. A large sedan that turns badly (turning circle of 12.8 m) must drive forward, down and up, between the
  street and the access, between the flights and to the aisles: its shortest forward paths (Dubins paths) are
  checked with its swept body against the walls, the core, the flights and the landings that cut the clearance of
  each floor, the entrance at the ground floor is sized by its quarter turns, and the slots on its paths are left
  free. The core takes two slots or the dead end of the aisle under the building, and the adapted spaces are next to
  it. The cellars of the dwellings (one per dwelling of two rooms or more) take slots near the core, two cellars per
  slot, before or after the spaces of the market target: both shares are options. When no layout holds the spaces
  of the PLU, the program turns to larger dwellings. In 3D, the plans of the floors (slabs cut around the flights,
  aisles, spaces, cellars) are plane faces half transparent.
- Housing showcase: the cores drawn to their sizes instead of a block. Each one holds its stair (two flights of 1.20 m,
  risers of 17 cm at most), its lift of 630 kg, its lobby, which is the airlock of the car park, and the ducts of its
  landing (electricity, water, smoke control of the 3rd family B). It comes through, with a landing serving both
  directions, or at an end, turned or mirrored: the layouts of the dwellings choose the arrangement. The dwellings open
  on the landings and the corridors only, which may turn beside the core, and the distance of their doors is walked to
  the door of the stair
- Housing showcase, fifth step: the interiors of the dwellings and the right to open windows. Each edge of a floor
  allows windows if the PLU allows them at its distance from the separative limit it faces (at least 1.90 m, Code
  civil art. 678), or is blind. The dwellings are laid out by parametric templates, on one façade or through the
  floor: living room, bedrooms, hall, bathroom and WC at their minimum sizes, doors and windows of 1/6 of the area.
  The split of the floors keeps only the dwellings whose interior is viable, trying the type under their area, and
  the partitions, doors and windows are priced. Where the zone allows building on the limits beyond the band along
  the street, a mass set back from them, with windows, is an option too, and so is a building of 15 m of depth along
  the street where the largest one is too deep to be lit. The templates are tried from the best share of useful area
  down, the rooms spread to the outline of the dwelling, the kitchen delimited in a corner of the living room where
  it opens on it, the corridors stop at their last door, and the dwellings sell for their useful area. The bedrooms
  are rated for their privacy (seen from the entrance door, near it, mixed with the day rooms, along their noise),
  which weighs on the choice of the interiors and of the split of the floors, with templates of night passages. The
  bathrooms, WCs and kitchens stand around waste water stacks that go through the floors, with the ground floor and
  the top floors laid out on the stacks of the usual floor, their offsets and their collector priced. The
  dwellings and their rooms have largest areas: a dwelling given too much area takes a bedroom more, gives bays to
  its neighbour or is split otherwise, and the ends of the corridors become storages. The share
  of large dwellings and the parking spaces that the PLU requires are checked on the dwellings laid out. The plans of
  the floors show the rooms, partitions, doors, windows and ducts, and the 3D shows the partitions and separating walls through the half transparent
  ground and neighbour buildings, grouped by level and by dwelling, each with its rooms, partitions, doors and
  windows.
- Housing showcase, fourth step: the dwellings and the balance of the developer. Each floor is cut into dwellings of
  types T1 to T5 in bays of the grid, through the floor from the landings or on one façade along corridors, following
  the mix of the program. The corridors may be long: the doors at 7 m from a stair (3rd family A) or at 15 m with
  smoke control (3rd family B), so that fewer cores save stairs and lifts against corridor area that does not sell.
  The dwellings sell at the prices of the new dwellings of each place, by type, floor and orientation, the social
  ones to a social landlord, and the balance of the developer (compte à rebours) gives the land charge of each design.
- Housing showcase, third step: the building, its cores and its structure over the car park. The building fills
  its envelope near the street, cut back to the footprint of the zone. The cores (a stair and a lift each) go up from
  the core of the car park, and more cores serve the floors beyond the reach of the doors from a stair (2nd and 3rd
  family A of the fire safety of dwellings) or the landings of more than 5 dwellings: the fewest cores and one more
  are options. The structure stands on the grid of the car park, with bearing walls or with columns and flat slabs,
  in bays of 5.00 m or 7.50 m; the car park adds columns between its slots under the walls of the building, and the
  walls over its aisle and its ramps need transfer beams. Each option is priced from the concrete, the formwork and
  the steel of its elements, with deeper footings in the shrinking and swelling clays of Bourg-la-Reine.
- High-speed train showcase (scripts/showcases/high_speed_train): a double-deck trainset inspired by the TGV M,
  designed in two steps. The architecture allocates envelopes, interfaces and mass budgets to the systems (carbodies,
  Jacobs and motor bogies, transformer, machine room, pantograph, air conditioning, doors, gangways, battery), then
  the systems are designed in their envelopes at nested detail levels (functional, coarse, detailed) and report their
  issues, which the architecture resolves before designing again. The trailer carbodies are built from their
  manufacturing parts (aluminium extrusions with truss cores, machined side walls, welded end underframes), the side
  wall panels of the zones merged by a boolean union of their side views into one continuous skin on each side, the
  belt rails carrying the upper floor fastened against its inner face. The power cars share the profile of the
  trailers, with roof fairings around the pantograph well, a three-pane windscreen in openings cut in the skin of the
  nose (a trimmed B-spline face), the tip of the nose a cover split in two halves hinged on its sides, hiding a
  Scharfenberg automatic coupler that the architecture moves back until it fits, a faired coupling to the end
  trailers, with a gangway for the crew inside its fairing at the level of the upper floor of the end trailer, closed
  by a door at each end, from which a service staircase goes down to the central corridor of the machine room under
  the roof at the profile of the trainset, the recess ending behind the pantograph, and a pantograph parametrized by
  its working height, raised to the contact wire of the catenary on one power car. The bogies have faired wheels with
  the GV 1/40 profile on 60E1 rails, along a platform, and the gauge, curve negotiation, headrooms, axle loads and
  reference figures are checked. In the smallest curve, the yaw of the bogies under the bodies sets how close the
  bodies go down behind the trailer bogies and the gap between the trailers. When an axle load exceeds its limit, the
  script proposes the carbody parts to redesign in detail to free some mass budget. A summary electrical design of the
  traction chain, from the traction needs, gives the dimensions and masses of the motors, converters, transformer,
  line filter for the 1.5 kV DC catenary and auxiliary equipment that the power cars accommodate in a machine room
  filled with cabinets up to the roof, along with the brake, signalling and low voltage equipment, their losses giving
  the airflows of the cooling units and of the blowers of the motors and the area of their aligned grilles on the body
  sides. The air conditioning unit of each trailer is sized by the heat balance of the trailer, as flat as its space
  allows: the platforms of the gangways go down over it, with a ramp or a few steps up to the upper floor in the
  central corridor. The trailers have steps down from a landing at the door threshold to the vestibule, at the level
  of the lower deck whose floor goes on under it, and an L-shaped staircase: the steps of a door, then its threshold
  landing extended to a flight in the rise of the body over the bogie, along a side wall, as close to it as the
  headroom under the sloping roof allows, its last steps winders turning onto the platform of the gangway, with a
  glazed guard rail around the stairwell and a partition closing the flight from the vestibule. The staircase sets the
  position of the doors, just beyond the foot of its flight. The staircase gives the upper floor its stairwell and a
  casing over the landing, starting further over the flight for the headroom going down, the stairwell closed by
  partitions up to the roof in front of it, the upper floor is notched over the doors to keep the headroom of the
  passengers stepping in, under closed casings going on up to the partition of the upper deck, the steps of the doors
  staying under these casings, the casing over the landing widened as far as the upper floor passage allows and the
  steps starting earlier for the rest. Partitions with glazed sliding doors close the saloons of both decks from the
  vestibule, the staircase and the platforms of the gangways, and bulkheads isolate the technical spaces over the
  bogies, from the lower deck at the end of the air conditioning and from the vestibule at the door end, beside the
  staircase

### Fixed

- Substation showcase (scripts/showcases/substation): a 63/20 kV outdoor substation designed on a real plot, read
  from an OpenStreetMap export and projected in a local metric frame. The insulation coordination gives the
  clearances in air of IEC 61936-1 and the area of the plot where live parts may stand, and the post insulators are
  sized for their insulation level, the pollution of the site and their cantilever load: the creepage distance is
  measured on the profile of the porcelain body whose revolution builds it, and the number and spacing of the sheds
  and the core diameter are found by iterations. A 63 kV line bay (disconnectors, circuit breaker, instrument
  transformers, surge arresters, gantry, busbars) is laid out by iterations on its architecture parameters: its live
  and earthed parts, reduced to capsules around 3D line segments, are checked for the clearances in the closed and
  open states of the disconnectors, and each violated clearance widens the phase spacing or the bay, or raises the
  busbars or the gantry. The tubes, the downlead and the post insulators are chosen for the current and the
  short-circuit forces, and the bay is placed on the plot inside the area for the live parts. The overhead line
  enters the bay from a lattice terminal tower beyond the fence: the sag of its regular spans sets the height of the
  crossarms, EN 50341-1 the spacing of the phases in a triangle, and the shielding angle the height of the earth wire
  peak, and the reach of the crossarms grows by iterations until the jumpers and the slack span down to the gantry
  keep their clearances. The 36 MVA HV/MV transformer is sized from its rating: voltage per turn and core section,
  the steps of the core placed on its circle by an optimization of their area, windings whose height gives the
  specified short-circuit impedance, losses, radiators along the tank (with fans when they do not fit), oil volume,
  conservator placed clear of the bushings, masses, and retention pit. The layout of the substation makes the line
  and transformer bays agree on the busbars running through them, compares the orders of the bays along the busbars
  by cost (firewalls between transformers closer than the fire separation of IEC 61936-1, staggered terminal towers,
  MV cables), adds the MV building, the road for the handling of the transformers and the cable trenches, and places
  the whole on the plot with the largest margin by a grid search, before the fence and its gate. The insulators have
  a simplified level of detail for the view of the whole substation. The substation is designed on three real plots
  of OpenStreetMap (a roomy one, a cramped one and an odd shaped one) with the real overhead lines arriving at them:
  one line bay per line, the terminal towers at the places of the real ones, oriented on the bisector of their spans,
  and the placement turns the substation so that the slack spans stay short and within the angle the gantries take.
  The tension strings get hardware lengths and the jumpers pass outside the crossarms when the lines turn at the
  towers, the long slack spans are tensioned to limit their sag, the layout falls back on more compact variants when
  it does not fit, and the placement checks the sides of the works, not only their corners, against concave plots,
  and keeps all the structures of the bays (gantries, posts, supports) inside the fence. The flexible conductors
  (downleads, slack spans, jumpers, lines, earth wires) are sweeps of their section along B-spline curves

### Fixed

- edges: `FullArc2D.polygonization`, `LineSegment3D.extrusion` and `revolution`, `Arc3D.extrusion` and `revolution`,
  `BSplineCurve3D.revolution` and `sweep`, and `BSplineCurve.from_bsplines` used `design3d.wires`, `surfaces` or
  `faces` without importing them, and raised an `AttributeError` unless the caller had imported these modules. They
  are now imported lazily by `design3d.edges`, as they import this module
- `-basis` for a `Basis2D`, and `-frame` and `frame1 - frame2` for a `Frame2D` raised a `TypeError`: they indexed
  the `Matrix22` inverse transfer matrix as a numpy array. The opposite of a `Frame2D` is now its inverse frame, its
  composition with the frame giving the global frame
- `Point2D` and `Point3D` follow the numpy 2 array protocol: `__array__` accepts the `dtype` and `copy` arguments.
  Converting a point no longer emits a `DeprecationWarning`, and products such as `numpy.dot(matrix, point)` no
  longer raise a `TypeError`
- curves: `Line2D.is_between_points`, `Circle2D.split` and `cut_by_line`, `Circle3D.split`, `extrusion` and
  `revolution`, and `Ellipse3D.trim` raised an `AttributeError` when the edges, wires, surfaces or faces modules had
  not been imported by the caller: design3d.curves now imports them, lazily to avoid a circular import
- Revolution of a line segment touching the axis for a full turn (end discs of `RevolvedProfile`): the disc is bounded
  by its circle only, as in `Cylinder`, instead of an arc joined to the axis by two superposed radii. Subtracting a
  shape around the axis, such as the hexagon socket of a screw, no longer raises an AttributeError
- Arc2D.point_belongs respects its `abs_tol` argument, instead of accepting points up to 0.5 % of the radius away from
  the arc. Points slightly outside faces bounded by arcs were considered as on them, and Boolean operations could
  randomly lose a face
- ClosedShell3D.point_inside: a ray passing close to an edge of the shell, without crossing it exactly, is ambiguous and
  another one is used. Its crossings of the two faces of the edge were counted twice, which randomly gave a wrong result
  and Boolean operations with a missing or an extra face
- Surface2D.random_point_inside no longer returns points on the edge of a hole: Boolean operations, which classify the
  faces with these points, could randomly lose a face with a hole
- `Line2D.create_tangent_circle` and `LineSegment2D.create_tangent_circle` give the circles tangent to two lines at
  a point of one of them, for parallel, perpendicular and concurrent lines. They raised a `TypeError`
- mesh: `Mesh.point_to_element` finds the element containing a point, inside or on its edges. It raised an
  `AttributeError`: `TriangularElement2D` had no primitives
- `ExtrudedProfile.volume` with a negative extrusion length, and `RevolvedProfile.volume` with a negative angle, are
  positive, as the volume of their shell
- `Frame3D.__neg__` returns the inverse frame: its origin is `-P⁻¹·O`, so that `frame + (-frame)` and
  `(-frame) + frame` are `OXYZ`. The origin lacked the minus sign
- `ToroidalFace3D.area` and `SphericalFace3D.area` give the area of the face, not the area of its parametric domain
- babylonjs viewer: orbiting around the point under the cursor no longer throws an error on pages that load the
  latest babylonjs from the CDN, such as the showcases of the website: the viewer read a private field of the camera
  (`_YToUpMatrix`), renamed `_yToUpMatrix` in babylonjs 9
- `VolumeModel.save_babylonjs_to_file` writes the same page as `babylonjs()`: the page shows the name of the model,
  which was missing, and the method takes the `merge_meshes` option
- `SphericalFace3D.bounding_box` contains the whole face, and so does the bounding box of a `Sphere`: it was the one
  of the outer contour only, a degenerate box around the seam half circle for a full sphere (giving a near-zero mesh
  size to spheres), and missed the equator of a band around it. It is now extended to the extrema of the coordinates
  of the sphere lying on the face, and to the inner contours
- `OpenShell3D.minimum_distance` returns the exact distance between shells whose closest faces are parallel planes
  facing each other, such as two blocks side by side: `PlaneFace3D.planeface_minimum_distance` only compared the
  edges of the faces, and the shell kept only the faces of one octree cell, selected by heuristic sampling, which
  could miss the closest faces. Face pairs are now visited by increasing bounding box distance until this lower
  bound cannot improve the result
- `ClosedPolygon2D.point_in_polygon` returns a point inside the polygon when its barycenter is outside or on its
  border: it raised an `UnboundLocalError` for most polygons, as it searched for the point along segments starting
  from the origin
- `BSplineSurface3D.grid2d_deformed` handles grids with a different number of points along x and y, and grids whose
  points are ordered along y first: it raised a `KeyError`, its column equations used the number of points along x
  and the deformed grid was split along the wrong dimension
- `BSplineFace3D.bounding_box` contains the whole face: it was computed from a 5 by 3 grid of points, which could
  miss the interior of the face, such as the top and bottom of a circle swept along a curve. It now samples the
  same grid as the triangulation, adapted to the control points of the surface
- `Wire.point_at_abscissa` at the full length of a wire ending with a closed curve (a `Contour2D` made of a single
  `Circle2D`, for instance) returns the start point of this curve instead of raising an AttributeError. Sweeping
  such a contour along a B-spline curve works
- RevolvedProfile.volume: no longer raises an AttributeError (stale `Vector3D.vector` attribute), and the revolution
  axis is expressed relative to the contour frame origin, so the volume is right when this origin is off the axis
- `ClosedPolygon2D.points_convex_hull` returns a valid convex hull: the gift wrapping could miss hull vertices or
  order them so that the polygon crossed itself, leaving points of the cloud outside of it, mostly with duplicated
  or aligned points. It now uses the monotone chain algorithm, giving the counterclockwise hull vertices from the
  highest point
- `ClosedPolygon2D.self_intersects` checks the intersections between the non-adjacent edges of the polygon, instead
  of segments between points sorted along x, which raised an `IndexError` on most polygons
- Boolean operations of closed shells with spherical, extrusion, revolution or B-spline faces no longer fail at once:
  these surfaces implement `is_coincident`. Extrusion, revolution and B-spline surfaces are coincident when one lies
  on the other, whatever their parametrizations. `ClosedShell3D.get_coincident_faces` compares the bounding boxes of
  non-planar faces instead of projecting them on the frame of the surface, which B-spline surfaces don't have
- RevolutionSurface3D.point_belongs returns False instead of raising an error for a point beyond the ends of the
  profile
- BSplineFace3D triangulation: the grid points at a vertex of the discretized boundary, up to rounding errors, are
  no longer kept beside it, which gave triangles with two coincident vertices, drawn as edges by the viewer
- ClosedShell3D.subtract: subtracting a disjoint shell returns the shell alone instead of both shells, and a shell
  inside the subtracted one returns an empty list instead of the subtracted shell
- ClosedShell3D.point_inside: a ray crossing the shell at an edge or a vertex no longer decides the result with a
  truncated count of crossings. Such rays are skipped in favor of an unambiguous one
- Boolean operations: dividing a face by a closed cutting contour keeps the face inside the contour when the face is
  also cut by open contours. The intersection of two crossing cylinders was missing a face
- Boolean operations between coaxial cylinders of the same radius no longer fail, and coincident non-planar faces are
  no longer compared through a planar projection, which removed valid faces
- Boolean operations: when coplanar faces of the result are adjacent along a part of an edge only, the edges are
  split at the vertices of the neighbor faces, so that the result is a conforming closed shell
- Boolean operations: shells touching only along an edge or at a vertex are left apart by `union` (instead of a
  non-manifold shell), and give an empty `intersection` and an unchanged shell by `subtract` and
  `subtract_to_closed_shell`
- Boolean operations: an empty result is an empty list for `intersection` and `subtract_to_closed_shell`, instead of
  a closed shell without faces
- ClosedShell3D.subtract_to_closed_shell: subtracting a shell strictly inside the shell returns the shell unchanged
  with a warning, as a void cannot be represented, instead of a shell made of both boundaries. A shell inside the
  subtracted one gives an empty list
- Boolean operations work on small parts: the area under which a face is degenerate and the offsets used to classify
  the faces are relative to the size of the faces and shells, instead of absolute values of up to 1e-4 m
- union_list_of_shells no longer empties the list it is given nor merges the faces of the given shells, and
  ClosedShell3D.merge_faces no longer modifies the list of faces given to the shell nor fails on coincident
  non-planar faces, which it leaves unmerged
- babylonjs: pages generated with `use_cdn=False` no longer fail on the `$` characters of the embedded javascript
  libraries
- MovingVolumeModel: babylonjs pages are no longer blank with numpy 2, which wrote the scene size as `np.float64(...)`
- Block: the bounding box encloses the block when its frame is not aligned with the axes, for instance a block
  placed in an assembly with a rotated frame, instead of being flattened
- STEP export: conical surfaces whose apex is not on their axis are no longer reimported with a radius divided by
  1000 (`ConicalSurface3D.to_step` wrote `ref_radius` in meters in a file declared in millimeters)
- STEP export: cones narrowing along their axis are written with a positive `semi_angle`, as required by STEP, by
  reversing their axis
- Arc3D: the bounding box is exact, instead of being computed on discretization points that miss the extrema of
  the arc
- Arc2D: the bounding rectangle is exact, instead of being computed on discretization points that miss the extrema
  of the arc. Bounding rectangles of 2D wires and contours, `Contour2D.bounding_points` and
  `Contour2D.point_inside` no longer reject points on or near the extreme points of arcs, such as the ends of a slot
- ArcEllipse2D, FullArcEllipse2D: the bounding rectangle is exact, instead of being computed on discretization points
  that miss the extrema of the arc
- ToroidalFace3D: the bounding box includes the extrema of the coordinates inside the face, such as the outer equator
  of a band around the torus, instead of only its boundary contour
- BSplineFace3D: triangulation of faces with few control points has interior vertices, instead of triangles joining
  distant boundary points away from the surface
- BSplineSurface3D: point inversion no longer gets stuck when it starts on the seam of a periodic surface
- BSplineSurface3D: parametric coordinate of an edge start/end lying on a singularity is taken from its neighbour
  parametric point, instead of an ill-conditioned point inversion
- BSplineSurface3D: point inversion near a singularity no longer depends on rounding to pick its starting point,
  which could give an open face contour on some platforms
- BSplineSurface3D: changing the sample size now resets the points evaluated on the previous sampling grid
- Vector3D.plot: the arrow is drawn with recent Matplotlib versions, which require `do_3d_projection` on 3D artists
- Package metadata: the license is the LGPL 2.1 of the LICENSE file, not a Creative Commons license
- Measure2D.plot: `ax` and `edge_style` are optional, as for other edges, and the axes are returned
- BoundingBox.center and BSplineSurface3D.decompose no longer keep the objects alive in a global cache
- BSplineCurve2D: `straight_line_area` is signed, as for arcs, and `straight_line_center_of_mass` is the center of
  mass of this area. Contour2D.center_of_mass is right for contours with B-spline edges
- Contour2D.area: holes joined to the outer loop at one point are subtracted, and full arcs, elliptic arcs and
  B-spline curves use their area instead of a triangulation of the discretized contour
- Arc2D.axial_symmetry: the arc lies on the symmetric circle, instead of the original one
- ClosedPolygon2D: the `name` argument is kept, instead of being passed as the reference path
- OpenedRoundedLineSegments2D and ClosedRoundedLineSegments2D: `invert` no longer fails, and keeps each radius on
  its point
- ClosedPolygon2D.offset: the sides are moved by the offset distance, instead of a distance depending on the angles
- Arc2D.direction_vector follows the direction of travel of clockwise arcs, instead of always turning
  counterclockwise
- Wire2D.offset and Contour2D.offset: contours with arcs tangent to their neighbouring edges, such as rounded
  profiles, are offset instead of failing
- RoundedLineSegments2D.offset_lines: a single line is offset, instead of being left in place, adjacent sides
  parallel to each other and the closing line of a closed contour no longer make it fail, and a free end of an
  opened wire moves along the normal of the lines
- ConicalFace3D.area and CylindricalFace3D.area: the area of the face, instead of the area of its 2D parametric
  surface, which was in radians times meters
- BSplineFace3D: line segment intersections, used by ray casting in `ClosedShell3D.point_inside`, no longer fail
  with a `ZeroDivisionError` on planar faces aligned with the axes, such as the sides of a loft between identical
  sections
- ConicalSurface3D: line and plane intersections of cones narrowing along their axis (negative `semi_angle`, as the
  rounded corners of drafted extrusions) are computed on the cone instead of its other nappe. Planes parallel to a
  generator give their parabola when their frame origin is off the cone axis, and planes perpendicular to the axis
  below the reference plane give the right circle. Subtracting drafted extrusions with rounded corners, such as a
  stamped cup, no longer fails with an `IndexError`
- ClosedShell3D.volume: the volume of shells that are not star-shaped from the center of their bounding box, such as a
  cup made by subtracting shells, is right. Each face is oriented by testing on which side the material is, by ray
  casting on the triangulation of the shell, instead of summing absolute tetrahedra volumes

### Changed

- New logo of design3d, in the README and the documentation, which also gets it as favicon
- Scripts written for volmdlr are ported to design3d and run by the CI: the tutorials, moved to `scripts/tutorials`,
  the distance scripts, the gear and random casing showcases, the moving block, the 2D meshes and the alpha wraps of
  STL files. `scripts/mesh/electric_machine.py` meshes the rotor and stator sections of an electric machine, drawn
  with parameters, and replaces `mesher.py` and `to_be_meshed.py` that held them as serialized volmdlr objects. The
  dessia_common workflows reading STEP and STL files become scripts reading them from streams
- STEP files of the examples and tests name design3d as their originating system instead of volmdlr
- babylonjs pages: babylonjs 9.38.1 replaces the 4.1 alpha embedded in the pages generated without the CDN, and the
  CDN is pinned to the same version instead of the latest release, so that both pages behave the same and a new
  babylonjs release cannot break the pages already published. Pages generated without the CDN weigh about 9 MB
  instead of 3 MB
- Package metadata for PyPI: description, keywords and classifiers (development status Beta, intended audiences,
  topics), the website as homepage, with the documentation and the showcases
- `VolumeModel.to_msh`, `VolumeModel.to_msh_stream`, `VolumeModel.to_msh_file` and `Surface2D.to_msh` mesh with
  `design3d.fem_mesher` instead of gmsh, with the same parameters. `to_msh_stream` writes a complete .msh file (with
  its entities), and no .geo file anymore: its `file_name` argument is unused. `to_msh_file` writes the mesh in the
  file `file_name` instead of the stream. The element size of an open shell, that the .geo file left undefined, is
  the square root of its area divided by `initial_mesh_size` and multiplied by `factor`
- BSplineSurface3D.from_points_interpolation and the NURBS interpolation and approximation functions are faster
  (a 100 x 36 grid, as in a sweep along a B-spline curve: 0.17 s to 0.01 s), with the same results. The points can
  also be given as an array
- Matplotlib plots of `Wire2D`, `Contour2D`, `Wire3D` and `ClosedPolygon2D` (and `Triangle2D`) no longer call
  `plt.show()`, which blocked the calling script until the window was closed: they draw on the axis and return it,
  as the other `plot` methods. Call `plt.show()` in the script to display the figure
- Boolean operations of ClosedShell3D (`union`, `subtract`, `subtract_to_closed_shell`, `intersection`) use a
  default tolerance of 1e-6 instead of 1e-8, as the faces and surfaces: shells closer than 1e-6 are in contact
- RoundedLineSegments2D: `offset` and `offset_lines` follow the convention of Wire2D, Contour2D and
  ClosedPolygon2D: a positive offset moves to the right of the direction of travel, which enlarges a counterclockwise
  contour. The sign of existing calls must be inverted
- design3d requires Python 3.12 or later
- Library messages go through `warnings` or `logging` instead of `print`, and warnings point to the calling code
- FlatElementError gives the element area in its message instead of printing it and plotting the element
- Contour2D.point_inside is faster: the center of mass of the contour is only computed when the polygon test fails,
  and it is cached
- BSplineSurface3D.point_inversion solves its 2x2 Newton systems directly instead of calling LAPACK, and iterates
  in a loop instead of recursing
- Importing design3d is about 2 s faster: matplotlib, trimesh, networkx, scikit-learn, `scipy.stats` and
  `scipy.integrate` are imported at their first use. `Arrow3D` moved from `design3d.core_compiled` to
  `design3d.utils.arrow3d`
- Reading STEP files, building faces from 3D contours, face intersections, Boolean operations and minimum distances
  of shells limit BLAS libraries to a single thread, which is 4 to 14 times faster on STEP files of B-spline faces.
  `design3d.utils.blas_threads.single_threaded_blas` applies the same limit to other computations
- The triangulation of B-spline faces with many control points, such as sweeps along a BSplineCurve3D, is up to
  25 times faster: `BSplineSurface3D.extract_curves` slices the control net instead of rebuilding the list of all its
  control points for each point of a boundary curve. `control_points_matrix` and `simplify_surface` also build the
  control points once

### Removed

- babylonjs pages no longer load or embed the babylonjs loaders, earcut and PEP, which the viewer does not use
- gmsh is not a dependency anymore. `VolumeModel.generate_msh_file`, which meshed a .geo file with gmsh, and the
  gmsh helpers `VolumeModel.get_nodes_lines` and `VolumeModel.get_elements_lines` are removed. The .geo files are
  still written by `to_geo`, for use with gmsh
- `design3d.core.determinant`, `Surface2D.split_at_centers` and `Point3D.babylon_script`, which were unused
- `RoundedLineSegments2D.get_offset_normal_vectors` and `RoundedLineSegments2D.get_offset_new_points`, helpers of
  `offset_lines` replaced by a simpler computation
- `Stl._dessia_methods`, a leftover of the Dessia platform, and the tutorial notebook for Google Colab

### Build

- moved source to src folder
- package metadata moved from setup.py to pyproject.toml, version computed from git tags by setuptools-scm
- ruff replaces black and pylint for formatting and linting, configured in pyproject.toml
- threadpoolctl is a dependency
