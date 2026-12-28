"""Joint inversion of a 2D ERT line and a gravity profile with SimPEG, coupled by the cross-gradient
(Gallardo & Meju 2003, https://doi.org/10.1029/2003GL017370; simpeg.regularization.CrossGradient).

The Geophysics suite runs this as a separate process:
    python joint_ert_gravity.py input.json output.json

input.json:  electrodes [x] (m, flat surface), abmn [[a, b, m, n]] (0-based), rhoa (ohm m), err (relative),
             station_x [m], gravity (Bouguer anomaly, mGal), gravity_err (mGal), coupling (0..1),
             iterations
The gravity datum is unknown, so the mean is removed from data and prediction: densities are contrasts.
Gravity is computed with prisms 20 km long across the line (a 2D body). It has little depth resolution of
its own; a depth weighting (Li & Oldenburg 1998) is applied.
"""
import json
import sys

import numpy as np
from discretize import TensorMesh
from simpeg import (data, data_misfit, directives, inverse_problem, inversion, maps, optimization,
                    regularization, simulation)
from simpeg.electromagnetics.static import resistivity as dc
from simpeg.potential_fields import gravity

CROSS_GRADIENT_SCALE = 1e2      # multiplier at coupling = 1, chosen on the synthetic test of this file


def make_mesh(electrodes):
    x = np.sort(np.asarray(electrodes, float))
    dx = np.median(np.diff(x)) / 2
    depth = (x[-1] - x[0]) / 4
    ncx = int(np.ceil((x[-1] - x[0]) / dx)) + 4
    ncz = int(np.ceil(depth / dx))
    pad = dx * 1.5 ** np.arange(1, 10)
    hx = np.r_[pad[::-1], np.full(ncx, dx), pad]
    hz = np.r_[pad[::-1], np.full(ncz, dx)]
    mesh = TensorMesh([hx, hz], origin=[x[0] - 2 * dx - pad.sum(), -hz.sum()])
    return mesh, depth, dx


def run(job):
    electrodes = np.asarray(job["electrodes"], float)
    abmn = np.asarray(job["abmn"], int)
    rhoa = np.asarray(job["rhoa"], float)
    mesh, depth, dx = make_mesh(electrodes)
    n = mesh.n_cells

    # --- ERT survey: one source per current pair, data kept in the order of the sources
    pairs = {}
    for i, (a, b, m, nn) in enumerate(abmn):
        pairs.setdefault((a, b), []).append(i)
    xz = lambda i: np.c_[electrodes[i], np.zeros(np.size(i))]
    sources, order = [], []
    for (a, b), rows in pairs.items():
        rx = dc.receivers.Dipole(xz(abmn[rows, 2]), xz(abmn[rows, 3]), data_type="apparent_resistivity")
        sources.append(dc.sources.Dipole([rx], xz(a)[0], xz(b)[0]))
        order += rows
    survey = dc.Survey(sources)
    survey.set_geometric_factor()
    wires = maps.Wires(("logc", n), ("dens", n))
    sim_dc = dc.Simulation2DNodal(mesh, survey=survey, sigmaMap=maps.ExpMap(nP=n) * wires.logc, nky=11)
    d_dc = data.Data(survey, dobs=rhoa[order],
                     standard_deviation=np.asarray(job["err"], float)[order] * np.abs(rhoa[order]))

    # --- gravity: 3D prisms with one very long cell across the line, same x-z cells and ordering
    station_x = np.asarray(job["station_x"], float)
    mesh3 = TensorMesh([mesh.h[0], [20000.0], mesh.h[1]], origin=[mesh.origin[0], -10000.0, mesh.origin[1]])
    rec = gravity.receivers.Point(np.c_[station_x, np.zeros_like(station_x), np.full(len(station_x), 0.05)],
                                  components=["gz"])
    g_survey = gravity.survey.Survey(gravity.sources.SourceField([rec]))
    forward = gravity.simulation.Simulation3DIntegral(mesh=mesh3, survey=g_survey,
                                                      rhoMap=maps.IdentityMap(nP=n),
                                                      store_sensitivities="ram")
    G = -np.asarray(forward.G, float)              # SimPEG gz is positive up; anomaly positive = excess mass
    G = G - G.mean(axis=0)
    obs = np.asarray(job["gravity"], float)
    obs = obs - obs.mean()
    g_err = np.full(len(obs), float(job["gravity_err"]))
    d_g = data.Data(g_survey, dobs=obs, standard_deviation=g_err)
    sim_g = simulation.LinearSimulation(G=G, model_map=wires.dens)
    sim_g.survey = g_survey
    dmis = (data_misfit.L2DataMisfit(data=d_dc, simulation=sim_dc)
            + data_misfit.L2DataMisfit(data=d_g, simulation=sim_g))

    # --- regularisation: smoothness for each model plus the cross-gradient between them
    start_logc = np.log(1.0 / np.median(rhoa))
    m0 = np.r_[np.full(n, start_logc), np.zeros(n)]
    z = -mesh.cell_centers[:, 1]
    depth_w = (z + dx) ** -1.0
    depth_w /= depth_w.max()
    reg_c = regularization.WeightedLeastSquares(mesh, mapping=wires.logc, reference_model=m0,
                                                alpha_s=1e-3, alpha_x=1.0, alpha_y=1.0)
    reg_d = regularization.WeightedLeastSquares(mesh, mapping=wires.dens, reference_model=m0,
                                                weights={"depth": depth_w}, alpha_s=1e-1, alpha_x=1.0,
                                                alpha_y=1.0)
    cross = regularization.CrossGradient(mesh, wire_map=wires)
    reg = reg_c + reg_d + float(job["coupling"]) * CROSS_GRADIENT_SCALE * cross

    opt = optimization.InexactGaussNewton(maxIter=int(job["iterations"]), cg_maxiter=30, cg_rtol=1e-3)
    problem = inverse_problem.BaseInvProblem(dmis, reg, opt)
    target = len(rhoa) + len(obs)
    history = []

    class Stop(directives.InversionDirective):
        def endIter(self):
            phi = [float(f(self.invProb.model)) for f in dmis.objfcts]
            history.append(phi)
            if phi[0] <= len(rhoa) and phi[1] <= len(obs):
                self.opt.stopNextIteration = True

    inv = inversion.BaseInversion(problem, directiveList=[
        directives.BetaEstimate_ByEig(beta0_ratio=1.0, random_seed=1),
        directives.BetaSchedule(coolingFactor=3.0, coolingRate=1), Stop()])
    model = inv.run(m0)

    pred_dc = np.empty(len(rhoa))
    pred_dc[order] = sim_dc.dpred(model)
    pred_g = sim_g.dpred(model)
    core = ((mesh.cell_centers[:, 0] >= electrodes.min()) & (mesh.cell_centers[:, 0] <= electrodes.max())
            & (mesh.cell_centers[:, 1] >= -depth))
    logc, dens = model[:n], model[n:]
    return {
        "x": mesh.cell_centers[core, 0].tolist(), "z": mesh.cell_centers[core, 1].tolist(),
        "resistivity": np.exp(-logc[core]).tolist(), "density_g_cm3": dens[core].tolist(),
        "gravity_predicted": pred_g.tolist(), "gravity_observed": obs.tolist(),
        "ert_chi2": float(np.mean(((pred_dc - rhoa) / (np.asarray(job["err"]) * rhoa)) ** 2)),
        "gravity_chi2": float(np.mean(((pred_g - obs) / g_err) ** 2)),
        "cross_gradient": float(cross(model)), "iterations": len(history), "n_data": target,
    }


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        job = json.load(f)
    result = run(job)
    with open(sys.argv[2], "w") as f:
        json.dump(result, f)
