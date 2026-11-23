# NADHIR website

NADHIR is a proposed non-invasive monitoring box for transformer substations in Tunisian factories. This website presents the concept and a simulated alert sequence. It runs independently of the Flask API, React dashboard and physical hardware.

## Start on Windows

1. Right-click **NADHIR-Website.zip**, select **Extract All**, then open the inner **nadhir-website** folder. Keep all folders together.
2. For a quick look, double-click **index.html**. For editing and reliable testing of 3D assets, use the local HTTP preview below.
3. In VS Code, choose **File → Open Folder** and select the folder containing **index.html**. Choose **Terminal → New Terminal** and select **PowerShell**. With Python 3 installed, run:

   ```powershell
   Get-Item .\index.html
   python --version
   python -m http.server 8000 --bind 127.0.0.1
   ```

4. Open **http://127.0.0.1:8000/** in your browser. Keep the terminal open. After an edit, press **Ctrl+S** in VS Code and **Ctrl+R** in the browser. Press **Ctrl+C** in the terminal to stop the server.

If Python is missing, use VS Code’s **Live Server** extension and choose **Open with Live Server** on index.html, or install Python 3 for Windows and reopen VS Code. If port 8000 is busy, use **8001** in both the command and URL. The site uses locally supplied assets and classic scripts. No npm installation, build step or batch file is required.

## Where to edit

| File or folder | Purpose |
|---|---|
| **index.html** | The eight sections, navigation, headings, explanatory copy, metadata, contact fields and viewer controls. |
| **css/style.css** | Brand colors, Cormorant SC and Manrope font declarations, spacing, responsive layout, card styles, viewer layout and entry animations. |
| **js/config.js** | Start here for **all five members and four partners**, public contact details, the optional form endpoint and the optional demo video. |
| **js/main.js** | Builds member and partner cards, manages active navigation, reveals, alert playback, the video and inquiry delivery. |
| **js/model3d.js** | Model geometry, camera, lighting, interaction and loading the 3D engine. |
| **js/vendor/** | Bundled local 3D engine and its license. Keep these files with the project. |
| **assets/images/** | Poster for the 3D viewer. |
| **assets/team/** | Member portraits. The supplied images are anonymous illustrations for the five unconfirmed profiles. |
| **assets/partners/** | Four neutral logo placeholders. Use approved artwork when affiliations are confirmed. |
| **assets/fonts/** | Local webfonts and license files. |
| **assets/** | Supplied logo, derived emblem and wordmark, sharing image, original transformer illustration and icon license. |

## Change a team member

Open **js/config.js** and find **const teamMembers**. Each object between braces describes one card. The website shows them in array order, starting at the top of the file.

| Current card | Entry to find | Current image path |
|---|---|---|
| First | Team member 01 | assets/team/member1.svg |
| Second | Team member 02 | assets/team/member2.svg |
| Third | Team member 03 | assets/team/member3.svg |
| Fourth | Team member 04 | assets/team/member4.svg |
| Fifth | Team member 05 | assets/team/member5.svg |

1. Place the approved photograph in **assets/team/**. JPG, PNG and WebP work well for photographs. SVG is supported for an illustration. Use a simple filename such as **member1.jpg**.
2. In that person’s object, change the value after **name** to their full name and the value after **role** to their actual position. Change **photo** to the image path with the correct extension. For example:

   ```javascript
   {
     name: "Full name here",
     role: "Confirmed role here",
     photo: "assets/team/member1.jpg",
   },
   ```

3. Save and refresh. Portraits fill a 5:4 frame using **object-fit: cover**. A centered face with space around it works well.
4. To reorder, move the entire object, including its braces and following comma. To add a member, copy one complete object and update its three values. To remove one, delete its entire object. Keep the surrounding square brackets.
5. To edit the team introduction, change the paragraph in **index.html**, in the section with **id="team"**.

## Change a partner

In the same **js/config.js**, find **const partners**. The entries numbered 01 through 04 currently use **assets/partners/partner1.svg** through **partner4.svg** respectively.

1. Place the approved logo in **assets/partners/**. A transparent PNG, SVG or WebP works well. JPG is also supported. Keep the correct extension.
2. Change **name** to the organization’s approved name and **logo** to its relative path. Set **website** to the complete HTTPS address if a clickable name is wanted, or leave it empty.

   ```javascript
   {
     name: "Confirmed organization name",
     logo: "assets/partners/partner2.png",
     website: "",
   },
   ```

3. Save and refresh. Each logo fits inside a consistent area using **object-fit: contain**, preserving its proportions.
4. Move an entire object to change display order. Copy an object to add a partner, or remove the object to remove that partner. Keep commas between entries.
5. Edit the introduction in **index.html** under **id="partners"** to change the partnership description.

**Paths are relative to index.html.** Write **assets/team/name.jpg** using forward slashes. A path such as **C:\\Users\\…** only identifies a file on your computer. Capitalization must match the filename on the host. To replace an image without editing its entry, replace it with the same filename and format; changing an extension alone does not convert an image.

## Product model

The source website contained a drawing of a distribution transformer. There was no photograph, engineering drawing or CAD file of the proposed NADHIR box. The interactive asset is a design concept made from three-dimensional geometry. The camera and microphone reflect the proposed sensing method. Case proportions, materials, fasteners, lens arrangement, rear surface and mounting details are illustrative. They do not specify validated hardware.

Choose **Explore in 3D** to inspect the enclosure. Rotate by dragging, use the zoom and reset buttons, and leave the viewer to resume swiping directly over the product. The inactive viewer lets normal page scrolling pass through. The poster provides a view of the concept before activation.

To adjust the shape, open **js/model3d.js** and find **createEnclosure(T)**. It returns the assembled Three.js group. Edit that function to change the case, lens, grille or mounting details. Keep the group centered on the origin, with +Y up and the lens facing +Z. The camera, lighting, zoom limits and controls are set in **createViewer**.

To use a future production GLB, put it in **assets/models/**, add **GLTFLoader** from the same Three.js release to the local engine bundle, and load the file in the asynchronous **createViewer** function. Replace the call to **createEnclosure(T)** with the loaded scene, center it and scale it to fit the framing. Test material and texture handling in both rendering paths and export a matching poster. The current viewer constructs all its geometry locally.

Front, back, side and top photographs taken square-on, one overall dimension and the official CAD or GLB would help match the real enclosure. Update **assets/images/model-poster.webp** alongside any replacement geometry so visitors see the same design before interaction.

## Change the location, email and phone number

1. Extract the ZIP and open the **nadhir-website** folder in VS Code.
2. Open **js/config.js**. Press **Ctrl+F** and search for **const SITE_CONFIG** near the bottom.
3. Find the three existing lines below. Type your details between the quotation marks and keep the commas.

   ```javascript
   location: "",
   email: "",
   telephone: "",
   ```

   | Field | What to enter |
   |---|---|
   | **location** | Your city and country, or the full address you want visitors to see. |
   | **email** | Your public email address, such as **hello@example.com**. The website creates the clickable email link. |
   | **telephone** | Your public number including the country code, such as **+216** followed by the eight digits for a Tunisian number. Spaces are fine. The website creates the call link. |

4. Press **Ctrl+S**, refresh the local preview and open **Contact**. Each empty value displays **To be confirmed**. You can fill in the three fields at different times.
5. Republish the updated folder to the same hosting project to show the changes on the live website.

## Existing demo, contact and branding

- In **js/config.js**, set **SITE_CONFIG.videoSrc** to the relative path of the real recording, for example **assets/nadhir-demo.mp4** after adding the file. Set **videoPoster** to an existing poster or leave it blank. A usable recording replaces the simulation with native video controls. Clear **videoSrc** to restore the interactive sequence.
- Edit the **scenario** array in **js/main.js** to change the fictional temperatures, times and event descriptions. The sequence illustrates proposed SMS and voice escalation. It sends no real notifications.
- To enable inquiry delivery, set **formEndpoint** to the public HTTPS endpoint issued by your form service. The form expects a Formspree-compatible POST with FormData and a JSON response. Visitors can type while the endpoint is empty. If they choose Send inquiry before delivery is configured, their entries stay in the form and a message explains that the inquiry was not sent. Confirm delivery in the actual service account before announcing availability. Keep private keys outside frontend files.
- Edit the **:root** variables in **css/style.css** to maintain the charter. The browser title, summary and social metadata are in **index.html**. Change the **og:image** URL to your public origin if hosting elsewhere.

## Troubleshooting

| What you see | What to check |
|---|---|
| An image is blank or shows a generic icon | Check its filename, extension, capitalization and folder against **js/config.js**. Open the image path directly on your local server. |
| Team or partner cards disappear after an edit | Compare the edited entry to the examples. Check commas, quotes, braces and square brackets. In the browser press **F12 → Console** to locate a syntax error. |
| The website displays older content | Save the file, confirm that the server is serving the edited folder, then use **Ctrl+F5**. |
| The 3D view is unavailable | Try the local HTTP preview and a current browser. Keep **js/vendor/** intact. The poster remains available when a viewer cannot start. |
| Text appears immediately | The reveal runs once when the top of the text reaches the middle of the screen. It takes 1.25 seconds. Reaching the bottom of the page also reveals any remaining visible text. With reduced motion enabled, content appears immediately. Text remains readable if animation is unavailable. |
| An inquiry stays on the page without being sent | The public form endpoint is empty or invalid. Configure it in **js/config.js** and test a submission to your own inbox. |

## Deploy in three steps

1. Extract the ZIP and test the folder containing **index.html**, **css/**, **js/** and **assets/** locally.
2. Upload that entire folder to your static host. For Netlify, sign in and use [Netlify Drop](https://app.netlify.com/drop). No build command is necessary.
3. Open the published HTTPS address in a private browser window and on a phone. Check the section links, open the model, run the simulated alert and verify your contact settings. Use the same hosting project for subsequent updates.

