function json = aib_run_case(modelName, alpha, ref, stopTime, winT0, winT1, runId, outDir)
%AIB_RUN_CASE  Run one simulation case and return metrics (+ waveform CSV).
%
%   json = aib_run_case(model, alpha, ref, stopTime, winT0, winT1, runId, outDir)
%
%   The model is NOT modified on disk. Every run overrides the controller
%   config through Simulink.SimulationInput, so repeated calls are independent,
%   reproducible and safe to interleave. This is the single MATLAB entry point
%   the AI layer needs in order to "change a parameter and run a simulation".
%
%   alpha    : firing angle in degrees (0..120 for this resistive-load bridge)
%   ref      : target mean voltage kept in cfg(3); unused in fixed-angle mode
%   stopTime : [] keeps the model default, otherwise override the stop time
%   winT0/T1 : measurement window in seconds (steady state by default 0.14-0.20)
%   runId    : identifier used for the CSV file name and the result record
%   outDir   : folder that receives <runId>.csv
if nargin < 2 || isempty(alpha),     alpha    = 30;   end
if nargin < 3 || isempty(ref),       ref      = 360;  end
if nargin < 4,                       stopTime = [];   end
if nargin < 5 || isempty(winT0),     winT0    = 0.14; end
if nargin < 6 || isempty(winT1),     winT1    = 0.20; end
if nargin < 7 || isempty(runId),     runId    = sprintf('run_%d', round(alpha)); end
if nargin < 8 || isempty(outDir),    outDir   = tempdir; end

validateattributes(alpha, {'numeric'}, {'scalar', 'real', 'finite', '>=', 0, '<=', 120});
if ~isfolder(outDir), mkdir(outDir); end

ctrl      = aib_control_block(modelName);
cfg       = [0 alpha ref 0 0.2 0.4];        % mode 0 = fixed firing angle
input     = Simulink.SimulationInput(modelName);
input     = input.setBlockParameter(ctrl, 'Value', mat2str(cfg));
if ~isempty(stopTime) && stopTime > 0
    input = input.setModelParameter('StopTime', num2str(stopTime));
end

tWall = tic;
simOut = sim(input);
wall  = toc(tWall);

% Discover what the model actually logged instead of assuming a fixed list:
% the three-phase model logs ud/id/alpha/meanUd, while the single-phase one
% also logs the source voltage us.
names = simOut.who;
t  = simOut.get('ud').Time;
ud = simOut.get('ud').Data;
id = simOut.get('id').Data;
if any(strcmp(names, 'us'))
    us = simOut.get('us').Data;
else
    us = nan(size(ud));               % not logged in this model
end
if any(strcmp(names, 'alpha'))
    al = simOut.get('alpha').Data;
    if numel(al) ~= numel(t)          % scalar / slow-rate log: expand to a constant
        al = al(end) * ones(size(t));
    end
else
    al = alpha * ones(size(t));
end

q = t >= winT0 & t < winT1;
if ~any(q)
    error('aib:emptyWindow', 'Measurement window [%g %g] s contains no samples', winT0, winT1);
end

res = struct();
res.runId        = runId;
res.model        = modelName;
res.signals      = names;
res.alpha        = alpha;
res.alphaApplied = mean(al(q));          % proves the parameter override took effect
res.mode         = cfg(1);
res.cfg          = cfg;
res.window       = [winT0 winT1];
res.stopTime     = t(end);
res.dt           = t(2) - t(1);
res.samples      = numel(t);

res.meanUd   = mean(ud(q));
res.meanId   = mean(id(q));
res.peakId   = max(id(q));
res.minUd    = min(ud(q));
res.maxUd    = max(ud(q));
res.rmsUd    = sqrt(mean(ud(q).^2));
res.rippleUd = res.maxUd - res.minUd;
res.rippleFactor = res.rippleUd / max(res.meanUd, eps);
% fraction of the window with the bridge actually conducting: tells a
% continuous-conduction case (1.0) from a discontinuous one (<1.0)
res.conductionRatio = mean(abs(ud(q)) > 1e-3);
res.wallSeconds  = wall;

csvPath = fullfile(outDir, [runId '.csv']);
fid = fopen(csvPath, 'w');
assert(fid > 0, 'aib:cannotWrite', 'Cannot write %s', csvPath);
fprintf(fid, 't,ud,id,us,alpha\n');
fclose(fid);
writematrix([t(q), ud(q), id(q), us(q), al(q)], csvPath, ...
    'Delimiter', 'comma', 'WriteMode', 'append');
res.csv = csvPath;
res.csvRows = sum(q);

json = jsonencode(res);
end
