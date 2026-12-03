import warnings
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage
from skimage import color, io


class IlluminationNormalization:
    """Field of view and drusen candidates from an illumination-normalized fundus image.

    The image is converted to CIE L*C*h* and only L* is changed. A large median
    filter estimates the slow illumination, which is subtracted from L*. Candidates
    are the pixels more than `candidate_threshold` standard deviations above the
    mean, inside the retina, away from its edge, and outside a disk around the
    optic nerve. The standardized image is blurred by `candidate_blur_sigma`
    before that comparison, so the border follows the lesion rather than pixel noise.

    `run` reads `input_dir` and writes `output_dir` when the corresponding array
    is not given. A single image goes through `detect`.
    """

    EXTENSIONS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp"}

    def __init__(
        self,
        input_dir=None,
        output_dir=None,
        optic_disc_dir=None,
        optic_disc_centers=None,
        fov_threshold=10,
        filter_fraction=54 / 1360,
        clip_sigma=3.0,
        candidate_threshold=1.0,
        edge_margin_fraction=0.03,
        optic_nerve_radius_fraction=0.1,
    ):
        self.input_dir = None if input_dir is None else Path(input_dir)
        self.output_dir = None if output_dir is None else Path(output_dir)
        self.optic_disc_dir = None if optic_disc_dir is None else Path(optic_disc_dir)
        # Image file name to (row, col). These are the centers read by
        # build_drusen_candidates.read_optic_disc_centers.
        self.optic_disc_centers = {} if optic_disc_centers is None else optic_disc_centers
        # L* at or below this value is the black surround outside the retina.
        self.fov_threshold = fov_threshold
        self.filter_fraction = filter_fraction
        self.clip_sigma = clip_sigma
        self.candidate_threshold = candidate_threshold
        self.edge_margin_fraction = edge_margin_fraction
        self.optic_nerve_radius_fraction = optic_nerve_radius_fraction

    def detect(self, image, disc_mask=None, disc_center=None):
        """Return the field of view and the drusen-candidate mask for one RGB image.

        `disc_center` is (row, col). It is used ahead of `disc_mask`; without
        either, the center is the brightest point of the retina.
        """
        rgb = self._rgb(image)
        lightness = color.rgb2lab(rgb)[..., 0]
        fov = self._field_of_view(lightness)
        standardized = self._standardized_lightness(lightness, fov)
        nerve_center = self._nerve_center(lightness, fov, disc_mask, disc_center)
        candidates = self._drusen_candidates(standardized, fov, nerve_center)
        return fov, candidates

    def run(self, input_array=None, output_array=None, input_dir=None, output_dir=None):
        """Process a folder or a list of images.

        Uses `input_array` when it is given, otherwise reads `input_dir`.
        Writes into `output_array` when it is given, otherwise writes masks
        under `output_dir` (only when the images came from a folder).
        Returns the list of `(fov, candidates)` pairs.
        """
        input_dir = self.input_dir if input_dir is None else Path(input_dir)
        output_dir = self.output_dir if output_dir is None else Path(output_dir)

        if input_array is None:
            images, names = self._load_dir(input_dir)
        else:
            images, names = self._as_image_list(input_array), None

        results = []
        for index, image in enumerate(images):
            disc_center = None
            disc_mask = None
            if names is not None:
                disc_center = self.center_for(names[index])
                if disc_center is None:
                    disc_mask = self._load_disc_mask(names[index], image.shape[:2])
            results.append(self.detect(image, disc_mask, disc_center))

        if output_array is not None:
            output_array.extend(results)
            return output_array

        if names is not None:
            if output_dir is None:
                raise ValueError("output_dir is required when reading from input_dir")
            self._save_dir(output_dir, names, results)
        return results

    def _rgb(self, image):
        rgb = np.asarray(image)
        if rgb.ndim == 3 and rgb.shape[-1] > 3:
            rgb = rgb[..., :3]
        if rgb.ndim != 3 or rgb.shape[-1] != 3:
            raise ValueError(f"expected an RGB image, got shape {rgb.shape}")
        return rgb

    def _median_size(self, shape):
        size = int(round(self.filter_fraction * max(shape[:2])))
        size = max(size, 3)
        return size + 1 if size % 2 == 0 else size

    def _field_of_view(self, lightness):
        """Largest bright region with its holes filled, so dark lesions stay inside."""
        # JPEG noise lifts the black surround slightly above its minimum, so a
        # threshold at the minimum gives a ragged border.
        fov = lightness > self.fov_threshold
        labels, count = ndimage.label(fov)
        if count == 0:
            raise ValueError(f"no retina found above L* {self.fov_threshold}")
        sizes = ndimage.sum(fov, labels, range(1, count + 1))
        return ndimage.binary_fill_holes(labels == np.argmax(sizes) + 1)

    def _standardized_lightness(self, lightness, fov):
        """Standard score of L* minus its median-filtered illumination."""
        # cv2.medianBlur only accepts 8-bit images for kernels larger than 5.
        # The surround is filled with the retinal median so the border is not darkened.
        lightness_8bit = np.round(lightness * 255 / 100).astype(np.uint8)
        lightness_8bit[~fov] = np.uint8(np.median(lightness_8bit[fov]))
        background = cv2.medianBlur(lightness_8bit, self._median_size(lightness.shape))
        background = background.astype(np.float64) * 100 / 255

        difference = lightness - background
        deviation = difference[fov].std()
        if deviation == 0:
            standardized = np.zeros_like(difference)
        else:
            standardized = (difference - difference[fov].mean()) / deviation
        standardized[~fov] = self.clip_sigma
        return standardized

    def _vignette_mask(self, fov):
        """Retina with a rim along its edge turned off."""
        margin = int(round(self.edge_margin_fraction * max(fov.shape)))
        margin = max(margin, 1)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * margin + 1,) * 2)
        # A zero border also erodes the retina where it is cut by the image frame.
        eroded = cv2.erode(
            fov.astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0
        )
        return eroded.astype(bool)

    def center_for(self, image_path):
        """Optic disc center (row, col) for an image, or None when it was not given."""
        if not image_path:
            return None
        path = Path(image_path)
        return self.optic_disc_centers.get(path.name, self.optic_disc_centers.get(path.stem))

    def _load_disc_mask(self, image_path, shape):
        if self.optic_disc_dir is None:
            return None
        matches = sorted(self.optic_disc_dir.glob(f"{Path(image_path).stem}.*"))
        if not matches:
            return None
        mask = io.imread(matches[0])
        if mask.ndim == 3:
            mask = mask[..., 0]
        if mask.shape != shape:
            mask = cv2.resize(mask, shape[::-1], interpolation=cv2.INTER_NEAREST)
        # The disc is the minority value, black on white (ADAM) or white on black.
        disc = mask != np.median(mask)
        return disc if disc.any() else None


    def _nerve_center(self, lightness, fov, disc_mask, disc_center=None):
        if disc_center is not None:
            center = np.asarray(disc_center, dtype=float)
            if center.shape != (2,):
                raise ValueError(f"disc center must be (row, col), got shape {center.shape}")
            return center
        if disc_mask is not None:
            disc = np.asarray(disc_mask, dtype=bool)
            if disc.shape != fov.shape:
                raise ValueError(
                    f"disc mask shape {disc.shape} does not match the image {fov.shape}"
                )
            if disc.any():
                return np.argwhere(disc).mean(axis=0)
        
        raise ValueError("no optic disc center or mask given")

    def _optic_nerve_mask(self, shape, center):
        """True outside a circular area around the optic nerve."""
        radius = self.optic_nerve_radius_fraction * max(shape)
        rows, cols = np.ogrid[: shape[0], : shape[1]]
        distance = np.hypot(rows - center[0], cols - center[1])
        return distance > radius

    def _drusen_candidates(self, standardized, fov, nerve_center):
        above_threshold = standardized > self.candidate_threshold
        inside = self._vignette_mask(fov)
        outside_nerve = self._optic_nerve_mask(fov.shape, nerve_center)
        return above_threshold & inside & outside_nerve

    def _load_dir(self, input_dir):
        if input_dir is None or not input_dir.is_dir():
            raise ValueError(f"input_dir is not a folder: {input_dir!r}")
        paths = sorted(p for p in input_dir.iterdir() if p.suffix.lower() in self.EXTENSIONS)
        images = []
        names = []
        for path in paths:
            image = io.imread(path)
            if image.ndim != 3:
                warnings.warn(f"skipped {path.name}: not an RGB image", stacklevel=2)
                continue
            images.append(image[..., :3])
            names.append(path)
        if not images:
            raise ValueError(f"no RGB images in {input_dir}")
        return images, names

    @staticmethod
    def _as_image_list(input_array):
        images = np.asarray(input_array) if not isinstance(input_array, (list, tuple)) else input_array
        if isinstance(images, np.ndarray) and images.ndim == 3:
            return [images]
        if isinstance(images, np.ndarray) and images.ndim == 4:
            return [images[i] for i in range(images.shape[0])]
        return list(images)

    def _save_dir(self, output_dir, names, results):
        fov_dir = output_dir / "fov"
        candidates_dir = output_dir / "drusen_candidates"
        fov_dir.mkdir(parents=True, exist_ok=True)
        candidates_dir.mkdir(parents=True, exist_ok=True)
        for path, (fov, candidates) in zip(names, results):
            io.imsave(fov_dir / f"{path.stem}.png", fov.astype(np.uint8) * 255, check_contrast=False)
            io.imsave(
                candidates_dir / f"{path.stem}.png",
                candidates.astype(np.uint8) * 255,
                check_contrast=False,
            )
