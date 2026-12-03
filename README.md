# Handpick Drusen

Fundus images live in `data/cfi_images`. The example images there are taken from [2]. This project finds the optic disc, builds drusen candidates, then lets you click the candidates that are drusen in `handpick_drusen.ipynb`.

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

![Handpick Drusen GUI.](artifacts/gui.png)

## Optic disc center

`preprocessing/locate_fovea_optic_disc.py` uses [fundus-image-toolbox](https://github.com/berenslab/fundus_image_toolbox) to locate the fovea and the optic disc. It writes those centers to `data/fovea.txt` and `data/optic_disc.txt`. Building drusen candidates reads the optic-disc center from `data/optic_disc.txt`.


## Generation of drusen candidates 

A method from [1] generates the drusen candidates.

- The sRGB image is converted to CIE L\*C\*h\*. L\* is lightness, C\* is chroma, and h\* is the hue angle. Only L\* is changed.
- **Image normalization.** A large median filter is applied to L\*. The neighborhood is about 4% of the longest image side (54 × 54 on a 1360 × 1024 image). Subtracting that filtered image from L\* gives the difference image D. Each pixel of D is converted to a standard score

  $$
  D_N = \frac{D - \mu_D}{\sigma_D},
  $$

  where μ<sub>D</sub> and σ<sub>D</sub> are the mean and standard deviation of D. D<sub>N</sub> is mapped onto the L\* range [0, 100]. The image is then converted back to sRGB. Hue and chroma stay unchanged.
- **Lightness threshold.** Drusen sit at least one standard deviation above the mean of D<sub>N</sub>. Because D<sub>N</sub> is already a standard score, that cutoff is D<sub>N</sub> > 1. Those pixels form the threshold mask M<sub>T</sub>.
- **Retinal boundary.** A rim along the edge of the retina, 3% of the longest image side, is removed. The remaining field of view is the vignette mask M<sub>V</sub>.
- **Optic nerve.** A disk centered on the optic nerve is turned off. Its radius is 10% of the longest image side. Pixels outside that disk form the mask M<sub>ON</sub>.
- **Candidate mask.** The drusen-candidate mask is the intersection of the three masks

  M<sub>DC</sub> = M<sub>T</sub> ∩ M<sub>V</sub> ∩ M<sub>ON</sub>


Experimental analysis of the normalized lightness shows where drusen sit relative to other structures. In the histogram below, blood vessels fall below the mean, the retinal wall is centered near 0, and drusen begin at about one standard deviation above the mean. The threshold mask therefore keeps pixels with D<sub>N</sub> > 1. Counts in the figure are scaled so each class peaks at 1.

![Typical normalized L* histograms for an image with drusen. Blue is blood vessel, green is retinal wall, and black is drusen.](artifacts/experimental_analysis.png)


The retinal field of view is found from the lightness channel. Pixels with L\* above 10 are kept. The black surround sits near 0, so this cutoff separates it from the retina. The largest connected component of those pixels is the retina, and its holes are filled so dark lesions inside the field of view stay included.

The grids below show the image and the mask from each step. The first grid is the original image, the lightness channel, the median-filtered illumination, and the difference image D. The second grid is the normalized image, the threshold mask M<sub>T</sub> (D<sub>N</sub> > 1), the field of view with the optic-nerve disk removed (M<sub>V</sub> ∩ M<sub>ON</sub>), and the candidate mask M<sub>DC</sub> overlaid on the fundus image.

![Original image, lightness channel, median blur, and difference image D.](artifacts/artifacts_generated_1.png)

![Normalized image, threshold mask, field of view with the optic nerve removed, and the candidate mask.](artifacts/artifacts_generated_2.png) 

## References 
[1] Santos-Villalobos, Hector, et al. "Statistical characterization and segmentation of drusen in fundus images." 2011 Annual International Conference of the IEEE Engineering in Medicine and Biology Society. IEEE, 2011.

[2] Wang W, Li X, Xu Z, Yu W, Zhao J, Ding D, Chen Y. Learning Two-Stream CNN for Multi-Modal Age-Related Macular Degeneration Categorization. IEEE J Biomed Health Inform. 2022 Aug;26(8):4111-4122. doi: 10.1109/JBHI.2022.3171523. Epub 2022 Aug 11. PMID: 35503853.
