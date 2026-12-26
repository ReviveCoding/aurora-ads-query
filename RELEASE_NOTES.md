# Release notes

## Technical report · 25 December 2026

The cost of a lookup in a shared advertising queue

A budget check costs less than an approval check. The ordering can reverse when a cheap lookup occupies the last worker needed by a more urgent request. The relevant cost includes waiting imposed on the other requests.

The expanded edition includes “How observations arrive in the campaign simulator” and the supporting calculations (8 pages).

[PDF](TECHNICAL_REPORT.pdf) · [LaTeX source](TECHNICAL_REPORT.tex) · [Short report](TECHNICAL_REPORT.md)

Build the PDF from the repository root with two runs of `pdflatex TECHNICAL_REPORT.tex`.
