function json = aib_lib_info(blockPath)
%AIB_LIB_INFO  Interface of one library block, read from a real instance.
%
%   Library paths such as 'powerlib/Power Electronics/Universal Bridge' only
%   resolve through the library browser, not through get_param, so the block is
%   instantiated in a scratch model, inspected, and removed again.
%
%   aib_lib_info('powerlib/Power Electronics/Universal Bridge')
scratch = 'aib_scratch_libinfo';
out = struct('ok', false, 'path', char(blockPath));
try
    if bdIsLoaded(scratch), close_system(scratch, 0); end
    new_system(scratch);
    add_block(char(blockPath), [scratch '/probe']);
    out.maskType = get_param([scratch '/probe'], 'MaskType');
    p = get_param([scratch '/probe'], 'Ports');
    out.signalPorts = sprintf('in %d / out %d', p(1), p(2));
    ph = get_param([scratch '/probe'], 'PortHandles');
    out.physicalPorts = sprintf('LConn %d / RConn %d', ...
        numel(ph.LConn), numel(ph.RConn));
    mn = get_param([scratch '/probe'], 'MaskNames');
    mv = get_param([scratch '/probe'], 'MaskValues');
    params = struct();
    for i = 1:numel(mn)
        v = mv{i};
        if numel(v) > 60, v = [v(1:60) '...']; end
        params.(mn{i}) = v;
    end
    out.params = params;
    out.ok = true;
catch err
    out.error = err.message;
end
close_system(scratch, 0);
json = jsonencode(out);
end
