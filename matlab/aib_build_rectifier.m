function json = aib_build_rectifier(modelName, outDir)
%AIB_BUILD_RECTIFIER  Build a 3-phase diode rectifier from scratch and run it.
%
%   Demonstrates "the agent creates the circuit model itself": every block is
%   added with add_block, every wire with add_line, the solver is configured,
%   the model is simulated and the result is checked against 1.35*U_ll.
%
%   json = aib_build_rectifier('ai_built_rectifier', outDir)
if nargin < 1 || isempty(modelName), modelName = 'ai_built_rectifier'; end
if nargin < 2 || isempty(outDir), outDir = tempdir; end
if ~isfolder(outDir), mkdir(outDir); end

if bdIsLoaded(modelName), close_system(modelName, 0); end
new_system(modelName);
open_system(modelName);

add = @(src, name, pos) add_block(src, [modelName '/' name], 'Position', pos);

% --- blocks ---------------------------------------------------------------
add('powerlib/Electrical Sources/Three-Phase Programmable Voltage Source', 'Vsrc',   [40 100 90 180]);
add('powerlib/Power Electronics/Universal Bridge',                        'Bridge', [170 95 240 185]);
add('powerlib/Measurements/Voltage Measurement',                          'Vmeas',  [300 95 340 145]);
add('powerlib/Measurements/Current Measurement',                          'Imeas',  [300 165 340 215]);
add('powerlib/Elements/Series RLC Branch',                                'Load',   [400 130 440 190]);
add('powerlib/powergui',                                                  'powergui', [40 250 90 290]);
add('simulink/Sinks/To Workspace',                                        'logUd',  [480 90 530 130]);
add('simulink/Sinks/To Workspace',                                        'logId',  [480 170 530 210]);

set_param([modelName '/Vsrc'], 'PositiveSequence', '[380 0 50]', ...
    'Amplitudes', '[1 1 1]', 'TimeValues', '[0 0.2 0.4]');
set_param([modelName '/Bridge'], 'Arms', '3', 'Device', 'Diodes', ...
    'Ron', '0.01', 'ForwardVoltage', '0');
set_param([modelName '/Load'], 'BranchType', 'R', 'Resistance', '20');
set_param([modelName '/powergui'], 'SimulationMode', 'Discrete', 'SampleTime', '1e-5');
set_param([modelName '/logUd'], 'VariableName', 'ud', 'SaveFormat', 'Timeseries');
set_param([modelName '/logId'], 'VariableName', 'id', 'SaveFormat', 'Timeseries');

% --- wiring ---------------------------------------------------------------
wire = @(from, to) add_line(modelName, from, to, 'autorouting', 'smart');
wire('Vsrc/RConn1', 'Bridge/LConn1');
wire('Vsrc/RConn2', 'Bridge/LConn2');
wire('Vsrc/RConn3', 'Bridge/LConn3');
wire('Bridge/RConn1', 'Imeas/LConn1');          % DC+ -> current sensor
wire('Imeas/RConn1', 'Load/LConn1');            % sensor -> load
wire('Load/RConn1', 'Bridge/RConn2');           % load -> DC-
wire('Vmeas/LConn1', 'Bridge/RConn1');          % voltage across the DC bus
wire('Vmeas/LConn2', 'Bridge/RConn2');
wire('Imeas/1', 'logId/1');
wire('Vmeas/1', 'logUd/1');

% --- solver + run ---------------------------------------------------------
set_param(modelName, 'Solver', 'FixedStepDiscrete', 'FixedStep', '1e-5', ...
    'StopTime', '0.1', 'SignalLogging', 'off');

res = struct();
res.model = modelName;
try
    simOut = sim(modelName);
    t = simOut.ud.Time;  v = simOut.ud.Data(:);
    i = simOut.id.Data(:);
    w = t >= 0.06 & t < 0.1;                    % last 2 line cycles
    res.ok = true;
    res.meanUd = mean(v(w));
    res.meanId = mean(i(w));
    res.peakId = max(i(w));
    res.rippleUd = max(v(w)) - min(v(w));
    res.theoryUd = 1.35 * 380;                  % ideal 6-pulse diode bridge
    res.errorPct = 100 * (res.meanUd - res.theoryUd) / res.theoryUd;
    res.samples = numel(t);
catch err
    res.ok = false;
    res.error = err.message;
    res.meanUd = NaN; res.meanId = NaN; res.peakId = NaN;
    res.rippleUd = NaN; res.theoryUd = 1.35 * 380; res.errorPct = NaN;
end

% --- save (keep the model loaded so the user can look at it) --------------
outFile = fullfile(outDir, [modelName '.slx']);
save_system(modelName, outFile);
set_param(modelName, 'Dirty', 'off');
res.file = outFile;
res.loaded = bdIsLoaded(modelName);
json = jsonencode(res);
end
