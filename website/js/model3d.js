/* NADHIR interactive enclosure study. All dimensions are illustrative proportions.
   Three.js and OrbitControls load only when a visitor activates the viewer. */
(() => {
  "use strict";

  const libraryPath = new URL(
    "vendor/three-orbit.min.js",
    document.currentScript.src,
  );
  const homePosition = [4.1, 2.6, 7.0];
  const zoomLimits = [0.78, 1.68];
  // Alpha-only ink derived from the supplied logo. Embedding the small decal
  // allows the model to work from a local file without cross-origin textures.
  const brandInk =
    "data:image/png;base64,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";
  let libraryPromise;

  function loadLibrary() {
    if (window.NadhirThree) return Promise.resolve(window.NadhirThree);
    if (!libraryPromise) {
      libraryPromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        const timer = setTimeout(fail, 15000);
        function fail() {
          clearTimeout(timer);
          script.remove();
          libraryPromise = null;
          reject(new Error("3D library could not load"));
        }
        script.src = libraryPath.href;
        script.onload = () => {
          clearTimeout(timer);
          if (window.NadhirThree) resolve(window.NadhirThree);
          else fail();
        };
        script.onerror = fail;
        document.head.append(script);
      });
    }
    return libraryPromise;
  }

  // Replace this function with a model loader when an approved CAD export is available.
  // The coordinate system has +Y up and +Z toward the front cover.
  function createEnclosure(T) {
    const group = new T.Group();
    const finish = (name, color, metalness, roughness) =>
      new T.MeshStandardMaterial({ name, color, metalness, roughness });
    const coating = finish("Powder-coated shell", 0x304962, 0.46, 0.5);
    const cover = finish("Satin front cover", 0x405971, 0.42, 0.43);
    const bevel = finish("Machined edge", 0x66839c, 0.74, 0.36);
    const seal = finish("Dark gasket", 0x101c29, 0.1, 0.83);
    const black = finish("Anodised optical mount", 0x1e2b38, 0.62, 0.34);
    const nickel = finish("Brushed stainless steel", 0x8a9eaa, 0.77, 0.3);
    const back = finish("Mounting plate", 0x44576b, 0.62, 0.49);
    const lensBlue = finish("Blue-coated optic", 0x204965, 0.56, 0.17);
    const lensInner = finish("Optical glass", 0x142c48, 0.61, 0.11);
    const hole = finish("Recess", 0x071321, 0.06, 0.93);
    const brass = finish("Amber witness mark", 0xd99a32, 0.33, 0.4);

    function add(geometry, material, x, y, z, name) {
      const mesh = new T.Mesh(geometry, material);
      mesh.position.set(x, y, z);
      mesh.name = name || material.name;
      group.add(mesh);
      return mesh;
    }
    function outline(width, height, radius) {
      const shape = new T.Shape();
      const x = -width / 2,
        y = -height / 2,
        r = radius;
      shape.moveTo(x + r, y);
      shape.lineTo(x + width - r, y);
      shape.quadraticCurveTo(x + width, y, x + width, y + r);
      shape.lineTo(x + width, y + height - r);
      shape.quadraticCurveTo(x + width, y + height, x + width - r, y + height);
      shape.lineTo(x + r, y + height);
      shape.quadraticCurveTo(x, y + height, x, y + height - r);
      shape.lineTo(x, y + r);
      shape.quadraticCurveTo(x, y, x + r, y);
      return shape;
    }
    function extrude(shape, depth, trim) {
      const geometry = new T.ExtrudeGeometry(shape, {
        depth,
        steps: 1,
        curveSegments: 5,
        bevelEnabled: trim > 0,
        bevelSegments: 2,
        bevelSize: trim,
        bevelThickness: trim,
      });
      geometry.translate(0, 0, -depth / 2);
      return geometry;
    }
    function block(w, h, d, corner, trim, material, x, y, z) {
      return add(extrude(outline(w, h, corner), d, trim), material, x, y, z);
    }
    function disk(radius, depth, material, x, y, z, segments = 36) {
      const geometry = new T.CylinderGeometry(radius, radius, depth, segments);
      geometry.rotateX(Math.PI / 2);
      return add(geometry, material, x, y, z);
    }
    function ring(
      outerRadius,
      innerRadius,
      depth,
      material,
      x,
      y,
      z,
      count = 48,
    ) {
      const outline = [];
      const verts = [];
      const index = [];
      // Flat annular crown and cylindrical outer/inner walls.
      for (const [r, axial, radial, normalZ] of [
        [innerRadius, depth / 2, 0, 1],
        [outerRadius, depth / 2, 0, 1],
        [outerRadius, depth / 2, 1, 0],
        [outerRadius, -depth / 2, 1, 0],
        [innerRadius, -depth / 2, -1, 0],
        [innerRadius, depth / 2, -1, 0],
      ]) {
        for (let j = 0; j < count; j++) {
          const angle = (2 * Math.PI * j) / count;
          const c = Math.cos(angle),
            s = Math.sin(angle);
          verts.push(r * c, r * s, axial);
          outline.push(radial * c, radial * s, normalZ);
        }
      }
      for (const row of [0, 2, 4]) {
        for (let j = 0; j < count; j++) {
          const a = row * count + j,
            b = row * count + ((j + 1) % count);
          index.push(a, a + count, b + count, a, b + count, b);
        }
      }
      const geometry = new T.BufferGeometry();
      geometry.setIndex(index);
      geometry.setAttribute("position", new T.Float32BufferAttribute(verts, 3));
      geometry.setAttribute("normal", new T.Float32BufferAttribute(outline, 3));
      return add(geometry, material, x, y, z);
    }
    const screwGeometry = new T.CylinderGeometry(0.065, 0.059, 0.025, 20);
    screwGeometry.rotateX(Math.PI / 2);
    const slotGeometry = new T.BoxGeometry(0.071, 0.011, 0.002);
    function screw(x, y, z, angle) {
      disk(0.079, 0.008, seal, x, y, z - 0.012, 20);
      add(screwGeometry, nickel, x, y, z);
      for (const a of [angle, angle + Math.PI / 2]) {
        add(slotGeometry, hole, x, y, z + 0.013).rotation.z = a;
      }
    }

    // Rear rail and four slotted mounting ears.
    block(2.86, 2.03, 0.09, 0.09, 0.018, back, 0, 0, -0.51);
    for (const x of [-1.38, 1.38]) {
      for (const y of [-0.72, 0.72]) {
        const ear = outline(0.61, 0.34, 0.09);
        const slot = new T.Path();
        const offset = 0.14 * Math.sign(x);
        slot.absellipse(offset, 0, 0.065, 0.077, 0, Math.PI * 2, true);
        ear.holes.push(slot);
        add(extrude(ear, 0.084, 0.012), back, x, y, -0.52);
      }
    }
    // Cast housing with longitudinal ribs and a separate lid gasket.
    block(2.73, 1.95, 0.91, 0.09, 0.04, coating, 0, 0, -0.01);
    for (const z of [-0.32, -0.145, 0.03, 0.205]) {
      block(2.78, 1.975, 0.041, 0.089, 0.013, coating, 0, 0, z);
    }
    block(2.83, 2.04, 0.058, 0.12, 0.009, seal, 0, 0, 0.464);
    block(2.85, 2.065, 0.15, 0.13, 0.026, cover, 0, 0, 0.558);
    // Split line and rear service cover remain visible when rotated.
    block(2.6, 1.76, 0.027, 0.09, 0.013, seal, 0, 0, -0.577);
    block(2.55, 1.71, 0.038, 0.081, 0.01, coating, 0, 0, -0.596);
    for (const x of [-1.12, 1.12]) {
      for (const y of [-0.68, 0.68])
        disk(0.049, 0.018, nickel, x, y, -0.624, 16);
    }
    for (const x of [-1.245, 1.245]) {
      for (const y of [-0.855, 0.855]) screw(x, y, 0.672, (x + y) * 0.8);
    }

    // Optical assembly: recessed well, raised barrel, metal rings and coated glass.
    const lx = -0.49,
      ly = 0.15;
    block(1.31, 1.19, 0.045, 0.15, 0.018, seal, lx, ly, 0.658);
    block(1.25, 1.13, 0.065, 0.13, 0.024, black, lx, ly, 0.696);
    disk(0.474, 0.08, seal, lx, ly, 0.755);
    disk(0.451, 0.15, black, lx, ly, 0.811);
    for (const z of [0.768, 0.798, 0.83])
      ring(0.456, 0.445, 0.01, bevel, lx, ly, z);
    ring(0.45, 0.372, 0.056, nickel, lx, ly, 0.87);
    ring(0.432, 0.38, 0.012, black, lx, ly, 0.905);
    disk(0.376, 0.013, lensBlue, lx, ly, 0.888);
    ring(0.347, 0.324, 0.01, black, lx, ly, 0.898);
    disk(0.296, 0.015, lensInner, lx, ly, 0.898);
    ring(0.222, 0.211, 0.007, lensBlue, lx, ly, 0.91);
    disk(0.172, 0.014, hole, lx, ly, 0.91);
    const glass = new T.SphereGeometry(
      0.275,
      32,
      14,
      0,
      Math.PI * 2,
      0,
      Math.PI,
    );
    const surface = add(glass, lensInner, lx, ly, 0.906);
    surface.scale.z = 0.105;
    const glint = finish("Optical highlight", 0x789db8, 0.5, 0.18);
    const reflection = add(
      new T.SphereGeometry(1, 16, 8),
      glint,
      lx - 0.075,
      ly + 0.105,
      0.933,
    );
    reflection.scale.set(0.054, 0.017, 0.003);
    reflection.rotation.z = 0.5;
    // A small physical alignment mark on the metal rim.
    const marker = add(
      new T.BoxGeometry(0.042, 0.049, 0.008),
      brass,
      lx,
      ly + 0.408,
      0.914,
    );
    marker.rotation.z = 0.025;

    // Perforated microphone grille on the front plate.
    const rowLengths = [3, 5, 5, 5, 3];
    rowLengths.forEach((length, row) => {
      for (let col = 0; col < length; col++) {
        const x = 0.62 + (col - (length - 1) / 2) * 0.086,
          y = 0.26 + (2 - row) * 0.086;
        disk(0.033, 0.004, bevel, x, y, 0.659, 12);
        disk(0.0255, 0.004, hole, x, y, 0.663, 12);
      }
    });
    const print = new T.MeshBasicMaterial({
      color: 0xffffff,
      transparent: true,
      depthWrite: false,
      toneMapped: false,
    });
    print.name = "Official NADHIR print";
    const nameplate = add(
      new T.PlaneGeometry(1.47, 0.268),
      print,
      -0.19,
      -0.702,
      0.662,
    );
    nameplate.userData.brandPrint = true;
    return group;
  }

  /* An orthographic software renderer keeps the same mesh inspectable on browsers
     without WebGL. A depth buffer handles fasteners, mounting slots and occlusion. */
  function softwareRenderer(T, canvas, model, decal) {
    const ctx = canvas.getContext("2d");
    if (!ctx) throw new Error("No canvas renderer");
    const chunks = [];
    const sun = new T.Vector3(-0.45, 0.8, 0.95).normalize();
    const reflected = new T.Vector3(0.9, 0.4, -0.5).normalize();
    const normal = new T.Vector3();
    const rgb = new T.Color();
    model.updateMatrixWorld(true);
    model.traverse((mesh) => {
      if (!mesh.isMesh) return;
      const geometry = mesh.geometry;
      const verts = geometry.getAttribute("position");
      const normals = geometry.getAttribute("normal");
      const normalTransform = new T.Matrix3().getNormalMatrix(mesh.matrixWorld);
      const indices =
        geometry.index?.array ||
        Uint32Array.from({ length: verts.count }, (_, i) => i);
      const colors = new Uint8Array(indices.length);
      for (let k = 0; k < indices.length; k += 3) {
        normal
          .fromBufferAttribute(normals, indices[k])
          .applyMatrix3(normalTransform)
          .normalize();
        const light =
          0.62 +
          0.95 * Math.max(0, normal.dot(sun)) +
          0.48 * Math.max(0, normal.dot(reflected));
        rgb
          .copy(mesh.material.color)
          .multiplyScalar(light)
          .convertLinearToSRGB();
        colors[k] = Math.min(255, rgb.r * 255);
        colors[k + 1] = Math.min(255, rgb.g * 255);
        colors[k + 2] = Math.min(255, rgb.b * 255);
      }
      chunks.push({
        mesh,
        verts,
        indices,
        colors,
        uv: geometry.getAttribute("uv"),
        print: mesh.userData.brandPrint,
        projected: new Float32Array(verts.count * 3),
      });
    });
    const matrix = new T.Matrix4();
    let frame, depth;
    function resize(w, h) {
      const ratio = Math.min(1, 720 / w, 540 / h);
      canvas.width = Math.max(1, Math.round(w * ratio));
      canvas.height = Math.max(1, Math.round(h * ratio));
      frame = ctx.createImageData(canvas.width, canvas.height);
      depth = new Float32Array(canvas.width * canvas.height);
    }
    function render(camera) {
      const w = canvas.width,
        h = canvas.height,
        pixels = frame.data;
      pixels.fill(0);
      depth.fill(Infinity);
      camera.updateMatrixWorld();
      for (const chunk of chunks) {
        const { mesh, verts, indices, colors, projected: p, uv, print } = chunk;
        matrix
          .multiplyMatrices(camera.projectionMatrix, camera.matrixWorldInverse)
          .multiply(mesh.matrixWorld);
        const m = matrix.elements;
        for (let i = 0; i < verts.count; i++) {
          const x = verts.getX(i),
            y = verts.getY(i),
            z = verts.getZ(i);
          p[i * 3] = ((1 + m[0] * x + m[4] * y + m[8] * z + m[12]) * w) / 2;
          p[i * 3 + 1] = ((1 - m[1] * x - m[5] * y - m[9] * z - m[13]) * h) / 2;
          p[i * 3 + 2] = m[2] * x + m[6] * y + m[10] * z + m[14];
        }
        for (let k = 0; k < indices.length; k += 3) {
          const a = indices[k] * 3,
            b = indices[k + 1] * 3,
            c = indices[k + 2] * 3;
          const bx = p[b] - p[a],
            by = p[b + 1] - p[a + 1],
            cx = p[c] - p[a],
            cy = p[c + 1] - p[a + 1];
          const area = bx * cy - by * cx;
          if (area > -0.001) continue;
          const xmin = Math.max(0, Math.floor(Math.min(p[a], p[b], p[c])));
          const xmax = Math.min(w - 1, Math.ceil(Math.max(p[a], p[b], p[c])));
          const ymin = Math.max(
            0,
            Math.floor(Math.min(p[a + 1], p[b + 1], p[c + 1])),
          );
          const ymax = Math.min(
            h - 1,
            Math.ceil(Math.max(p[a + 1], p[b + 1], p[c + 1])),
          );
          for (let y = ymin; y <= ymax; y++) {
            const dy = y + 0.5 - p[a + 1];
            for (let x = xmin; x <= xmax; x++) {
              const dx = x + 0.5 - p[a],
                v = (dx * cy - dy * cx) / area,
                u = (bx * dy - by * dx) / area;
              if (v < 0 || u < 0 || u + v > 1) continue;
              const position = y * w + x;
              const z =
                p[a + 2] +
                v * (p[b + 2] - p[a + 2]) +
                u * (p[c + 2] - p[a + 2]);
              if (z >= depth[position]) continue;
              if (print) {
                const mixUV = (axis) =>
                  uv.array[2 * indices[k] + axis] * (1 - v - u) +
                  uv.array[2 * indices[k + 1] + axis] * v +
                  uv.array[2 * indices[k + 2] + axis] * u;
                const tx = Math.max(
                  0,
                  Math.min(decal.width - 1, Math.floor(mixUV(0) * decal.width)),
                );
                const ty = Math.max(
                  0,
                  Math.min(
                    decal.height - 1,
                    Math.floor((1 - mixUV(1)) * decal.height),
                  ),
                );
                if (decal.data[(ty * decal.width + tx) * 4 + 3] < 100) continue;
              }
              depth[position] = z;
              const off = position * 4;
              pixels[off] = colors[k];
              pixels[off + 1] = colors[k + 1];
              pixels[off + 2] = colors[k + 2];
              pixels[off + 3] = 255;
            }
          }
        }
      }
      ctx.putImageData(frame, 0, 0);
    }
    return { resize, render };
  }

  async function createViewer(T, host, canvas) {
    const model = createEnclosure(T);
    const scene = new T.Scene();
    scene.add(model);
    const camera = new T.OrthographicCamera(-2, 2, 2, -2, 0.1, 45);
    camera.position.fromArray(homePosition);
    camera.lookAt(0, 0, 0);
    const image = new Image();
    image.src = brandInk;
    await image.decode();
    const texture = new T.Texture(image);
    texture.colorSpace = T.SRGBColorSpace;
    texture.needsUpdate = true;
    model.traverse((mesh) => {
      if (mesh.userData.brandPrint) {
        mesh.material.map = texture;
        mesh.material.needsUpdate = true;
      }
    });
    let output;
    const options = {
      alpha: true,
      antialias: true,
      powerPreference: "low-power",
    };
    const gl = canvas.getContext("webgl2", options);
    if (gl) {
      const gpu = new T.WebGLRenderer({ canvas, context: gl, ...options });
      gpu.setPixelRatio(Math.min(devicePixelRatio || 1, 1.75));
      gpu.setClearColor(0x0b1f3a, 0);
      scene.add(new T.HemisphereLight(0xf2f6ff, 0x8492a1, 2));
      for (const [position, intensity, color] of [
        [[-3, 5, 6], 3.2, 0xffffff],
        [[4, 2, 4], 1.7, 0xcadff6],
        [[2, 4, -5], 3, 0xc9e5ff],
      ]) {
        const light = new T.DirectionalLight(color, intensity);
        light.position.set(...position);
        scene.add(light);
      }
      output = {
        resize: (w, h) => gpu.setSize(w, h, false),
        render: () => gpu.render(scene, camera),
      };
    } else {
      const decalCanvas = document.createElement("canvas");
      decalCanvas.width = image.width;
      decalCanvas.height = image.height;
      const ctx = decalCanvas.getContext("2d");
      ctx.drawImage(image, 0, 0);
      output = softwareRenderer(
        T,
        canvas,
        model,
        ctx.getImageData(0, 0, image.width, image.height),
      );
    }
    const orbit = new T.OrbitControls(camera, canvas);
    const motion = matchMedia("(prefers-reduced-motion: reduce)");
    orbit.enablePan = false;
    orbit.enableDamping = !motion.matches;
    orbit.dampingFactor = 0.13;
    orbit.minZoom = zoomLimits[0];
    orbit.maxZoom = zoomLimits[1];
    orbit.rotateSpeed = 0.72;
    orbit.zoomSpeed = 0.72;
    orbit.minPolarAngle = 0.035;
    orbit.maxPolarAngle = Math.PI - 0.035;
    orbit.touches.TWO = T.TOUCH.DOLLY_ROTATE;
    orbit.saveState();
    let active = false,
      queued = 0,
      inView = true;
    function requestRender() {
      if (active && inView && !document.hidden && !queued)
        queued = requestAnimationFrame(draw);
    }
    function draw() {
      queued = 0;
      orbit.update();
      output.render(camera);
    }
    function resize() {
      const w = host.clientWidth,
        h = host.clientHeight;
      if (!w || !h) return;
      const height = Math.max(3.48, (4.25 * h) / w);
      camera.top = height / 2;
      camera.bottom = -height / 2;
      camera.right = (height * w) / h / 2;
      camera.left = -camera.right;
      camera.updateProjectionMatrix();
      output.resize(w, h);
      requestRender();
    }
    orbit.addEventListener("change", requestRender);
    motion.addEventListener("change", () => {
      orbit.enableDamping = !motion.matches;
      requestRender();
    });
    if ("ResizeObserver" in window) new ResizeObserver(resize).observe(host);
    else window.addEventListener("resize", resize);
    if ("IntersectionObserver" in window)
      new IntersectionObserver(([entry]) => {
        inView = entry.isIntersecting;
        requestRender();
      }).observe(host);
    document.addEventListener("visibilitychange", requestRender);
    function command(action) {
      if (!active) return;
      if (action === "reset") {
        orbit.reset();
      } else if (action === "in" || action === "out") {
        camera.zoom = T.MathUtils.clamp(
          camera.zoom * (action === "in" ? 1.18 : 1 / 1.18),
          orbit.minZoom,
          orbit.maxZoom,
        );
        camera.updateProjectionMatrix();
      } else {
        const sphere = new T.Spherical().setFromVector3(
          camera.position.clone().sub(orbit.target),
        );
        if (action === "left") sphere.theta -= 0.17;
        if (action === "right") sphere.theta += 0.17;
        if (action === "up")
          sphere.phi = Math.max(orbit.minPolarAngle, sphere.phi - 0.14);
        if (action === "down")
          sphere.phi = Math.min(orbit.maxPolarAngle, sphere.phi + 0.14);
        camera.position.setFromSpherical(sphere).add(orbit.target);
      }
      orbit.update();
      requestRender();
    }
    return {
      command,
      setActive(value) {
        active = value;
        orbit.enabled = value;
        if (value) {
          resize();
          requestRender();
        } else {
          cancelAnimationFrame(queued);
          queued = 0;
        }
      },
    };
  }

  const host = document.querySelector("[data-product-viewer]");
  if (!host) return;
  const canvas = host.querySelector("canvas"),
    poster = host.querySelector("[data-viewer-poster]");
  const toggle = host.querySelector("[data-viewer-toggle]"),
    status = host.querySelector("[data-viewer-status]");
  let viewer,
    active = false;
  function setActive(value) {
    active = value;
    host.dataset.active = String(value);
    canvas.hidden = !value;
    poster.hidden = value;
    canvas.tabIndex = value ? 0 : -1;
    toggle.setAttribute("aria-pressed", String(value));
    toggle.textContent = value ? "Exit 3D view" : "Explore in 3D";
    viewer?.setActive(value);
    if (value) canvas.focus({ preventScroll: true });
    else toggle.focus({ preventScroll: true });
    status.textContent = value
      ? "3D view active. Drag or use arrow keys to rotate. Use plus or minus to zoom. Press Escape to exit."
      : "3D view closed.";
  }
  toggle.addEventListener("click", async () => {
    if (active) {
      setActive(false);
      return;
    }
    toggle.disabled = true;
    toggle.textContent = "Opening 3D…";
    try {
      if (!viewer)
        viewer = await createViewer(await loadLibrary(), host, canvas);
      setActive(true);
    } catch {
      canvas.hidden = true;
      poster.hidden = false;
      toggle.textContent = "Retry 3D view";
      status.textContent =
        "The viewer could not start. The product illustration is available.";
    } finally {
      toggle.disabled = false;
    }
  });
  host.addEventListener("click", (event) => {
    const button = event.target.closest("[data-viewer-action]");
    if (button) viewer?.command(button.dataset.viewerAction);
  });
  host.addEventListener("keydown", (event) => {
    if (!active) return;
    if (event.key === "Escape") {
      event.preventDefault();
      setActive(false);
      return;
    }
    if (event.target !== canvas) return;
    const actions = {
      ArrowLeft: "left",
      ArrowRight: "right",
      ArrowUp: "up",
      ArrowDown: "down",
      "+": "in",
      "=": "in",
      "-": "out",
      Home: "reset",
    };
    if (actions[event.key]) {
      event.preventDefault();
      viewer.command(actions[event.key]);
    }
  });
})();
