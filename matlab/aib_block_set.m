function json = aib_block_set(modelName, blockPath, param, value, persist)
%AIB_BLOCK_SET  Write one dialog parameter of a block on the live model.
%   persist = false (default): only the in-memory model changes; the .slx file
%   is left untouched, so experiments stay reproducible.
%   persist = true: save_system afterwards (the model file is modified).
if nargin < 4
    error('aib:badArg', 'value is required');
end
if nargin < 5 || isempty(persist)
    persist = false;
end
full = aib_resolve_block(modelName, blockPath);
before = aib_str(get_param(full, param));
set_param(full, param, char(value));
after = aib_str(get_param(full, param));
info = struct();
info.block = full;
info.param = param;
info.before = before;
info.after = after;
info.persisted = logical(persist);
if persist
    save_system(modelName);
end
json = jsonencode(info);
end

function s = aib_str(v)
if ischar(v)
    s = v;
elseif isnumeric(v)
    s = mat2str(v);
else
    s = '<value>';
end
end
