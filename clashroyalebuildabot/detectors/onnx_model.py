import ctypes.util
import functools
import importlib.util
import sys
from typing import cast

import numpy as np
import onnxruntime as ort
from loguru import logger

CUDA = "CUDAExecutionProvider"
DML = "DmlExecutionProvider"
CPU = "CPUExecutionProvider"


def _cuda_libraries_installed() -> bool:
    """Whether cuDNN is there: from the gpu extra's pip wheels, or
    installed system-wide."""
    try:
        if importlib.util.find_spec("nvidia.cudnn") is not None:
            return True
    except ModuleNotFoundError:  # no nvidia wheels at all
        pass
    return ctypes.util.find_library("cudnn") is not None


@functools.cache
def _providers() -> list[str]:
    """The execution providers to use, fastest first.

    onnxruntime-gpu can't find the CUDA and cuDNN libraries installed as
    pip wheels (nvidia-cublas and friends) on its own, so they're loaded
    first. Without them, the CUDA provider fails to load and onnxruntime
    quietly falls back to the CPU, which is about ten times slower.

    On Windows with AMD/Intel GPUs, DirectML is used instead of CUDA
    via onnxruntime-directml.
    """
    available = ort.get_available_providers()

    # CUDA path (NVIDIA)
    if CUDA in available:
        if _cuda_libraries_installed():
            try:
                ort.preload_dlls()
            except Exception as e:
                logger.warning(f"Couldn't preload the CUDA libraries: {e}")
            return [CUDA, CPU]
        logger.info(
            "The models run on the CPU. With an NVIDIA GPU, run "
            "`uv sync --extra gpu` to run them on the GPU; the unit "
            "detector runs several times faster there."
        )

    # DirectML path (AMD/Intel on Windows)
    if DML in available:
        logger.info("Using DirectML (GPU) for ONNX inference.")
        return [DML, CPU]

    if CUDA not in available and DML not in available:
        if sys.platform == "win32":
            logger.info(
                "No GPU provider found. Install onnxruntime-directml for "
                "AMD/Intel GPU support, or onnxruntime-gpu for NVIDIA."
            )
        else:
            logger.info(
                "The models run on the CPU. With an NVIDIA GPU, run "
                "`uv sync --extra gpu` to run them on the GPU."
            )
    return [CPU]


@functools.cache
def _session_options() -> ort.SessionOptions:
    """Session options tuned for the active provider. DirectML needs
    sequential execution and memory patterns disabled."""
    opts = ort.SessionOptions()
    if DML in _providers():
        opts.enable_mem_pattern = False
        opts.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
    return opts


class OnnxModel:
    """An ONNX model on the fastest provider there is.

    Models take one uint8 RGB batch in NHWC layout and give one output; the
    cast, scaling and any transpose are folded into the graph.
    """

    def __init__(self, path: str) -> None:
        self.path = path
        providers = _providers()
        self.session = ort.InferenceSession(
            path, sess_options=_session_options(), providers=providers
        )
        active = self.session.get_providers()
        if CUDA in providers and CUDA not in active:
            logger.warning(
                f"{path} runs on the CPU: the CUDA provider didn't load. "
                "Check that the CUDA and cuDNN libraries match "
                "onnxruntime-gpu's version."
            )
        if DML in providers and DML not in active:
            logger.warning(
                f"{path} runs on the CPU: DirectML provider didn't load."
            )
        input_ = self.session.get_inputs()[0]
        self.input_name = input_.name
        output = self.session.get_outputs()[0]
        self.output_name = output.name
        # Its dimensions; a dynamic one is a name, not an int.
        self.output_shape: tuple[int | str, ...] = tuple(output.shape)
        # (height, width) of the images it takes.
        self.input_size: tuple[int, int] = tuple(input_.shape[1:3])

    def __call__(self, batch: np.ndarray) -> np.ndarray:
        outputs = self.session.run(
            [self.output_name], {self.input_name: batch}
        )
        return cast("np.ndarray", outputs[0])


@functools.cache
def load(path: str) -> OnnxModel:
    """One model per file and process, shared by every part that uses it:
    loading one isn't free."""
    return OnnxModel(path)
