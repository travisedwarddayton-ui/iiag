"""Upstream-source harvesting subsystem.

The IIAG portal consolidates ~49 external sources. This package harvests those
sources *directly and in full* for the 54 African countries, with a
catalog-as-contract completeness model: each adapter enumerates the source's
own catalog, pulls everything in it, then reconciles captured-vs-available and
emits an explicit gap report. Nothing is dropped silently.
"""
