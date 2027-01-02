"""Exercise the public epoch API by listing recognized waveform types."""

from sanpy2.epochs import WaveformType


if __name__ == "__main__":
    for waveform_type in WaveformType:
        print(waveform_type.value)
