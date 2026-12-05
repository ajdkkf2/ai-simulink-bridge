function json = aib_build_bridge(modelName, alphaDeg, outDir)
%AIB_BUILD_BRIDGE  Build a 3-phase fully controlled thyristor bridge from scratch.
%   No PLL block: the source is ideal 50 Hz, so the synchronising angle is just
%   2*pi*50*t from a Clock. That keeps the model self-contained while still
%   producing genuinely phase-controlled output.
if nargin < 1 || isempty(modelName), modelName = 'ai_built_bridge'; end
if nargin < 2 || isempty(alphaDeg), alphaDeg = 30; end
if nargin < 3 || isempty(outDir), outDir = tempdir; end
if ~isfolder(outDir), mkdir(outDir); end

if bdIsLoaded(modelName), close_system(modelName, 0); end
new_system(modelName);
open_system(modelName);
add = @(src, name, pos) add_block(src, [modelName '/' name], 'Position', pos);

% --- power stage -----------------------------------------------------------
add('powerlib/Electrical Sources/Three-Phase Programmable Voltage Source', 'Vsrc',   [30 110 80 190]);
add('powerlib/Power Electronics/Universal Bridge',                        'Bridge', [150 105 220 195]);
add('powerlib/Measurements/Voltage Measurement',                          'Vmeas',  [270 100 310 150]);
add('powerlib/Measurements/Current Measurement',                          'Imeas',  [270 170 310 220]);
add('powerlib/Elements/Series RLC Branch',                                'Load',   [370 140 410 200]);
add('powerlib/powergui',                                                  'powergui', [30 250 80 290]);

% --- control: alpha, synchronising angle, enable ---------------------------
add('simulink/Sources/Constant', 'alpha', [30 20 70 40]);
add('simulink/Sources/Clock',    'clock', [30 55 60 75]);
add('simulink/Math Operations/Gain', 'wtGain', [85 55 125 75]);
add('simulink/Sources/Constant', 'enable', [30 90 70 110]);
try, load_system('spsPulseGeneratorThyristor6PulseLib'); catch, end
add('spsPulseGeneratorThyristor6PulseLib/Pulse Generator (Thyristor, 6-Pulse)', 'pulse', [160 20 215 110]);

set_param([modelName '/alpha'], 'Value', num2str(alphaDeg));
% Clock 默认就是仿真时间
set_param([modelName '/wtGain'], 'Gain', '2*pi*50');
set_param([modelName '/enable'], 'Value', '0');   % 示例模型里 Enable 就是 0
set_param([modelName '/pulse'], 'GenType', '6-pulse', 'pwidth', '120', 'Ts', '1e-5');

% --- logging ---------------------------------------------------------------
add('simulink/Sinks/To Workspace', 'logUd', [470 100 520 140]);
add('simulink/Sinks/To Workspace', 'logId', [470 170 520 210]);

% --- parameters ------------------------------------------------------------
set_param([modelName '/Vsrc'], 'PositiveSequence', '[380 0 50]', ...
    'Amplitudes', '[1 1 1]', 'TimeValues', '[0 0.2 0.4]');
set_param([modelName '/Bridge'], 'Arms', '3', 'Device', 'Thyristors', ...
    'Ron', '0.01', 'ForwardVoltage', '0');
set_param([modelName '/Load'], 'BranchType', 'R', 'Resistance', '20');
set_param([modelName '/powergui'], 'SimulationMode', 'Discrete', 'SampleTime', '1e-5');
set_param([modelName '/logUd'], 'VariableName', 'ud', 'SaveFormat', 'Timeseries');
set_param([modelName '/logId'], 'VariableName', 'id', 'SaveFormat', 'Timeseries');

% --- wiring ---------------------------------------------------------------
wire = @(a, b) add_line(modelName, a, b, 'autorouting', 'smart');
wire('alpha/1', 'pulse/1');            % firing angle (deg)
wire('clock/1', 'wtGain/1');
wire('wtGain/1', 'pulse/2');           % synchronising angle (rad)
wire('enable/1', 'pulse/3');
wire('pulse/1', 'Bridge/1');           % 6 gate pulses

wire('Vsrc/RConn1', 'Bridge/LConn1');
wire('Vsrc/RConn2', 'Bridge/LConn2');
wire('Vsrc/RConn3', 'Bridge/LConn3');
wire('Bridge/RConn1', 'Imeas/LConn1');
wire('Imeas/RConn1', 'Load/LConn1');
wire('Load/RConn1', 'Bridge/RConn2');
wire('Vmeas/LConn1', 'Bridge/RConn1');
wire('Vmeas/LConn2', 'Bridge/RConn2');
wire('Imeas/1', 'logId/1');
wire('Vmeas/1', 'logUd/1');

% --- run -------------------------------------------------------------------
set_param(modelName, 'Solver', 'FixedStepDiscrete', 'FixedStep', '1e-5', ...
    'StopTime', '0.1', 'SignalLogging', 'off');

res = struct('model', modelName, 'alpha', alphaDeg);
try
    simOut = sim(modelName);
    t = simOut.ud.Time; v = simOut.ud.Data(:); i = simOut.id.Data(:);
    w = t >= 0.06 & t < 0.1;
    res.ok = true;
    res.meanUd = mean(v(w));
    res.meanId = mean(i(w));
    res.rippleUd = max(v(w)) - min(v(w));
    res.theoryUd = 2.34 * 220 * cosd(alphaDeg);
    res.errorPct = 100 * (res.meanUd - res.theoryUd) / res.theoryUd;
catch err
    res.ok = false;
    res.error = err.message;
    res.meanUd = NaN; res.theoryUd = 2.34 * 220 * cosd(alphaDeg); res.errorPct = NaN;
end

outFile = fullfile(outDir, [modelName '.slx']);
save_system(modelName, outFile);
set_param(modelName, 'Dirty', 'off');
res.file = outFile;
json = jsonencode(res);
end
