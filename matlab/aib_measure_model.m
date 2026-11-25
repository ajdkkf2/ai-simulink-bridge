function json = aib_measure_model(modelName, winStart, winEnd)
%AIB_MEASURE_MODEL  Run any model and return the numbers logged inside it.
%
%   Used by the verification gate: the agent builds/edits a model with the
%   Simulink toolkit, then this function actually runs it and hands back what
%   the model produced. Convention: the model must log its DC-side signals as
%   `ud` and/or `id` (To Workspace / signal logging). Nothing else is assumed,
%   so it works for any topology the agent builds.
if nargin < 1 || isempty(modelName)
    error('aib:badArg', 'modelName is required');
end
if nargin < 2 || isempty(winStart), winStart = NaN; end
if nargin < 3 || isempty(winEnd),   winEnd   = NaN; end

[mdir, mname, mext] = fileparts(modelName);
if isempty(mext), mext = '.slx'; end
if ~isempty(mdir), addpath(mdir); end
if ~bdIsLoaded(mname)
    load_system(fullfile(mdir, [mname mext]));
end

res = struct();
res.model = mname;
tWall = tic;
try
    simOut = sim(mname);
catch err
    res.ok = false;
    res.error = err.message;
    res.signals = {};
    json = jsonencode(res);
    return
end
res.wallSeconds = toc(tWall);
res.ok = true;
names = simOut.who;
res.signals = names;

pick = @(cands) aib_pick_signal(simOut, names, cands);
[ud, t] = pick({'ud', 'Ud', 'u_d', 'udc', 'Udc'});
[id, ~] = pick({'id', 'Id', 'i_d', 'idc', 'Idc'});

if isempty(ud)
    res.ok = false;
    res.error = 'no DC voltage signal found; log it as `ud` (To Workspace)';
    json = jsonencode(res);
    return
end
if numel(t) < 2
    res.ok = false;
    res.error = 'logged signal has fewer than 2 samples';
    json = jsonencode(res);
    return
end

if isnan(winStart), winStart = max(t(1), t(end) - 0.1); end
if isnan(winEnd),   winEnd   = t(end);                  end
w = t >= winStart & t <= winEnd;
if ~any(w)
    res.ok = false;
    res.error = sprintf('window [%g %g] s holds no samples (t ends at %g)', ...
        winStart, winEnd, t(end));
    json = jsonencode(res);
    return
end

res.window = [winStart winEnd];
res.samples = numel(t);
res.meanUd = mean(ud(w));
res.rippleUd = max(ud(w)) - min(ud(w));
if ~isempty(id)
    res.meanId = mean(id(w));
    res.peakId = max(id(w));
else
    res.meanId = NaN; res.peakId = NaN;
end
json = jsonencode(res);
end

function [data, t] = aib_pick_signal(simOut, names, candidates)
data = []; t = [];
for i = 1:numel(candidates)
    hit = names(strcmpi(names, candidates{i}));
    if isempty(hit), continue; end
    try
        ts = simOut.get(hit{1});
        data = ts.Data(:);
        t = ts.Time(:);
        return
    catch
    end
end
end
