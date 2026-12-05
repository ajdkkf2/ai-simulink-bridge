function json = aib_build_from_spec(specJson, outDir)
%AIB_BUILD_FROM_SPEC  Build ANY Simulink model described by a JSON spec.
%
%   The spec is a small declarative language: blocks (any library path), their
%   parameters, the wires between ports, solver settings, extra logging taps.
%   This makes the builder topology-agnostic: what to build is knowledge, how to
%   build it is this function.
%
%   {
%     "name": "my_model",
%     "stopTime": "0.1",
%     "solver": {"Solver": "FixedStepDiscrete", "FixedStep": "1e-5"},
%     "blocks": [
%       {"name": "Vsrc",
%        "library": "powerlib/Electrical Sources/Three-Phase Programmable Voltage Source",
%        "position": [30 110 80 190],
%        "params": {"PositiveSequence": "[380 0 50]"}}
%     ],
%     "lines": [["Vsrc/RConn1", "Bridge/LConn1"]],
%     "log": [{"name": "ud", "from": "Vmeas/1"}],
%     "measure": {"window": [0.06 0.1]},
%     "arrange": false
%   }
if nargin < 2 || isempty(outDir), outDir = tempdir; end
if ~isfolder(outDir), mkdir(outDir); end

spec = jsondecode(specJson);
if ~isfield(spec, 'name') || isempty(spec.name)
    error('aib:badSpec', 'spec.name is required');
end
modelName = char(spec.name);
res = struct('ok', false, 'model', modelName, 'blocks', 0, 'lines', 0);

try
    if bdIsLoaded(modelName), close_system(modelName, 0); end
    new_system(modelName);
    open_system(modelName);

    % ---------------- blocks ----------------
    blocks = spec.blocks;
    if isstruct(blocks)
        blocks = num2cell(blocks);
    end
    for i = 1:numel(blocks)
        b = blocks{i};
        if ~isfield(b, 'library') || isempty(b.library)
            error('aib:badSpec', 'block %d has no library', i);
        end
        if isfield(b, 'name') && ~isempty(b.name)
            bname = char(b.name);
        else
            bname = sprintf('blk_%d', i);
        end
        path = [modelName '/' bname];
        args = {};
        if isfield(b, 'position') && numel(b.position) == 4
            args = {'Position', double(b.position(:)')};
        end
        lib = char(b.library);
        parts = strsplit(lib, '/');
        try, load_system(parts{1}); catch, end   % 让库先就位
        add_block(lib, path, args{:});
        if isfield(b, 'params') && isstruct(b.params)
            f = fieldnames(b.params);
            for k = 1:numel(f)
                v = b.params.(f{k});
                if isnumeric(v) || islogical(v)
                    v = mat2str(v);
                end
                set_param(path, f{k}, char(v));
            end
        end
        res.blocks = res.blocks + 1;
    end

    % ---------------- wiring ----------------
    if isfield(spec, 'lines') && ~isempty(spec.lines)
        lines = spec.lines;
        if iscell(lines) && ~iscell(lines{1}), lines = {lines}; end
        for i = 1:numel(lines)
            pair = lines{i};
            add_line(modelName, char(pair{1}), char(pair{2}), 'autorouting', 'smart');
            res.lines = res.lines + 1;
        end
    end

    % ---------------- logging taps ----------------
    if isfield(spec, 'log') && ~isempty(spec.log)
        logs = spec.log;
        if isstruct(logs), logs = num2cell(logs); end
        for i = 1:numel(logs)
            lg = logs{i};
            vname = char(lg.name);
            add_block('simulink/Sinks/To Workspace', [modelName '/log_' vname], ...
                'Position', [560 60 + 60*(i-1), 610, 100 + 60*(i-1)]);
            set_param([modelName '/log_' vname], 'VariableName', vname, ...
                'SaveFormat', 'Timeseries');
            add_line(modelName, char(lg.from), ['log_' vname '/1'], 'autorouting', 'smart');
        end
    end

    % ---------------- solver / model params ----------------
    if isfield(spec, 'stopTime') && ~isempty(spec.stopTime)
        set_param(modelName, 'StopTime', char(spec.stopTime));
    end
    if isfield(spec, 'solver') && isstruct(spec.solver)
        f = fieldnames(spec.solver);
        for k = 1:numel(f)
            v = spec.solver.(f{k});
            if isnumeric(v), v = num2str(v); end
            set_param(modelName, f{k}, char(v));
        end
    end
    set_param(modelName, 'SignalLogging', 'off');

    % ---------------- layout ----------------
    if isfield(spec, 'arrange') && logical(spec.arrange)
        try, Simulink.BlockDiagram.arrangeSystem(modelName); catch, end
    end

    % ---------------- save ----------------
    outFile = fullfile(outDir, [modelName '.slx']);
    save_system(modelName, outFile);
    set_param(modelName, 'Dirty', 'off');
    res.file = outFile;

    % ---------------- measure ----------------
    if isfield(spec, 'measure') && ~isempty(spec.measure)
        win = [0.06 0.1];
        if isfield(spec.measure, 'window') && numel(spec.measure.window) == 2
            win = double(spec.measure.window(:)');
        end
        simOut = sim(modelName);
        names = simOut.who;
        res.signals = names;
        t = [];
        for i = 1:numel(names)
            try
                s = simOut.get(names{i});
                if isa(s, 'timeseries') && ~isempty(s.Time)
                    t = s.Time(:);
                    break
                end
            catch
            end
        end
        if isempty(t), t = (0:numel(win)-1)'; end
        w = t >= win(1) & t <= win(2);
        if ~any(w), w = true(size(t)); end
        for i = 1:numel(names)
            try
                s = simOut.get(names{i});
                if isa(s, 'timeseries') && ~isempty(s.Data)
                    d = s.Data(:);
                    if numel(d) == numel(t)
                        res.metrics.(names{i}) = struct( ...
                            'mean', mean(d(w)), 'peak', max(d(w)), 'min', min(d(w)));
                    end
                end
            catch
            end
        end
    end
    res.ok = true;
catch err
    res.ok = false;
    res.error = err.message;
end
json = jsonencode(res);
end
