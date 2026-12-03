# Handpick Drusen

Fundus images live in `data/cfi_images`. This project finds the optic disc, builds drusen candidates, then lets you click the candidates that are drusen in `handpick_drusen.ipynb`.

Run the notebook from top to bottom. The first code cell only sets paths and imports. After that:

1. **Locate the fovea and optic disc.** Writes `data/fovea.txt` and `data/optic_disc.txt`. The candidate step reads the optic-disc centers.
2. **Build the candidates.** Writes a candidate mask under `data/drusen_candidates` and a field-of-view mask under `data/fov`.
3. **Check progress.** Lists images that already have a saved drusen mask.
4. **Load one image.** Set `IMAGE_NAME` to a file stem in `data/cfi_images`.
5. **Pick the drusen.**

A click selects the whole connected component. A click within a few pixels of a small candidate still selects it.

- **drusen**: the candidate is a drusen (green).
- **non drusen**: the candidate is not a drusen (blue).
- **erase**: back to unlabelled (yellow outline).

Clicking a candidate that already has the selected label clears it. With **Lasso** ticked, drawing a loop on the right image gives every candidate inside it the selected label. Zoom and pan with the toolbar; clicks are ignored while the zoom or pan tool is active.

**Save** writes one PNG per image to `data/drusen_masks` and `data/non_drusen_masks`. Opening an image again reloads those masks.
