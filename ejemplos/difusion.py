"""Hace la figura de difusion.tex con ROOT: campanas.pdf para LaTeX y campanas.json para la web.

Con el .json junto al .pdf, la página muestra la gráfica viva (se acerca y se lee con el cursor).
"""
import ROOT

ROOT.gROOT.SetBatch(True)
ROOT.gStyle.SetOptStat(0); ROOT.gStyle.SetPadTickX(1); ROOT.gStyle.SetPadTickY(1)
M = 1_000_000
azar = ROOT.TRandom3(1905)

c = ROOT.TCanvas("campanas", "", 1200, 720)
c.SetMargin(.1, .03, .13, .04)
marco = c.DrawFrame(-125, 0, 125, .0445, ";posici#acute{o}n x;densidad p(x, n)")
for e in (marco.GetXaxis(), marco.GetYaxis()):
    e.SetTitleSize(.048); e.SetLabelSize(.042)
marco.GetYaxis().SetTitleOffset(1.02); marco.GetXaxis().SetTitleOffset(1.15)

leyenda = ROOT.TLegend(.68, .66, .95, .92); leyenda.SetBorderSize(0); leyenda.SetTextSize(.042)
guarda = []
for n, color in ((100, "#1565c0"), (400, "#ef6c00"), (1600, "#2e7d32")):
    h = ROOT.TH1D(f"h{n}", "", 125, -250, 250)               # barras de ancho 4: dos posiciones posibles en cada una
    for _ in range(M):
        h.Fill(2 * azar.Binomial(n, .5) - n)
    print(f"{n} & {h.GetStdDev() ** 2:.2f} & {n * (2 / M) ** .5:.2f} & {(h.GetStdDev() ** 2 - n) / (n * (2 / M) ** .5):+.1f} \\\\")
    h.Scale(1 / h.Integral("width"))
    h.SetLineColor(ROOT.TColor.GetColor(color)); h.SetLineWidth(2)
    g = ROOT.TF1(f"g{n}", f"exp(-x*x/(2*{n}))/sqrt(2*pi*{n})", -125, 125); g.SetNpx(500); g.SetTitle("gaussiana")
    g.SetLineColor(ROOT.kBlack); g.SetLineWidth(1)
    h.Draw("hist same"); g.Draw("same"); leyenda.AddEntry(h, f"n = {n}", "l"); guarda += [h, g]
leyenda.Draw()
c.SaveAs("campanas.pdf"); c.SaveAs("campanas.json")
