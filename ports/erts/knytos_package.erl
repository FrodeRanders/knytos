%% SPDX-License-Identifier: Apache-2.0
%% Host-only resource/BEAM validation. No application callback executes here.
-module(knytos_package).
-export([validate/0, make_boot/0]).

%% Host-only release generation with the pinned, unmodified systools_make.
%% The input application modules are never loaded or called by this helper.
make_boot() ->
    try
        [KernelResource,StdlibResource,Metadata,Inputs,Output] = init:get_plain_arguments(),
        {ok,[{application,kernel,Props}]} = file:consult(KernelResource),
        Env = proplists:get_value(env,Props),
        Kernel = {application,kernel,lists:keyreplace(env,1,Props,{env,
            lists:keystore(logger,1,lists:keystore(logger_level,1,Env,
                {logger_level,warning}),{logger,[{handler,default,knytos_erts_logger,#{}}]})})},
        {ok,Json} = file:read_file(Metadata),
        #{<<"applications">> := Apps} = json:decode(Json),
        Library = filename:join(filename:dirname(Output),"boot-inputs"),
        KernelDir = filename:join([Library,"kernel-11.0.4","ebin"]),
        StdlibDir = filename:join([Library,"stdlib-8.1.1","ebin"]),
        ok = filelib:ensure_dir(filename:join(KernelDir,"kernel.app")),
        ok = filelib:ensure_dir(filename:join(StdlibDir,"stdlib.app")),
        ok = file:write_file(filename:join(KernelDir,"kernel.app"),
                             io_lib:format("~tp.~n",[Kernel])),
        {ok,_} = file:copy(StdlibResource,filename:join(StdlibDir,"stdlib.app")),
        Paths = [KernelDir,StdlibDir] ++
            [filename:join(Inputs,binary_to_list(maps:get(<<"application">>,A))) || A <- Apps],
        RelApps = [{kernel,"11.0.4"},{stdlib,"8.1.1"}] ++
            [{binary_to_atom(maps:get(<<"application">>,A)),
              binary_to_list(maps:get(<<"version">>,A)),temporary} || A <- Apps],
        Release = {release,{"Knytos native application","1"},{erts,"17.1.1"},RelApps},
        Stem = filename:rootname(Output,".boot"),
        ok = file:write_file(Stem ++ ".rel",io_lib:format("~tp.~n",[Release])),
        {ok,systools_make,[]} = systools_make:make_script(Stem,Stem,
            [silent,no_warn_sasl,no_dot_erlang,{path,Paths}]),
        halt(0)
    catch Class:Reason ->
        io:format(standard_error,"Invalid native boot image: ~p:~p~n",[Class,Reason]),
        halt(2)
    end.

validate() ->
    try
        [Dir,Kernel,Stdlib,Output|Dependencies] = init:get_plain_arguments(),
        Directories = [Dir|Dependencies],
        true = length(Directories) =< 8,
        Apps = [validate_application(D,Kernel,Stdlib) || D <- Directories],
        [Root|_] = Apps,
        true = is_binary(maps:get(callback,Root)), % The service root must be active.
        Names = [maps:get(application,A) || A <- Apps],
        true = length(Names) =:= length(lists:usort(Names)),
        unique_across(Apps,modules),
        unique_across(Apps,registered),
        Known = [<<"kernel">>,<<"stdlib">>|Names],
        lists:foreach(fun(A) ->
            [] = [D || D <- maps:get(dependencies,A),not lists:member(D,Known)]
        end,Apps),
        Order = visit(maps:get(application,Root),Apps,[],[]),
        true = length(Order) =:= length(Apps), % Reject unused supplied applications.
        ByName = maps:from_list([{maps:get(application,A),A} || A <- Apps]),
        % JSON objects contain metadata only; no callback is executed by this tool.
        Result = #{application => maps:get(application,Root),
                   applications => [maps:get(N,ByName) || N <- Order]},
        ok = file:write_file(Output,json:encode(Result)),
        halt(0)
    catch Class:Reason ->
        io:format(standard_error,"Invalid native application resource/BEAM set: ~p:~p~n",[Class,Reason]),
        halt(2)
    end.

validate_application(Dir,Kernel,Stdlib) ->
        [Resource] = filelib:wildcard(filename:join(Dir,"*.app")),
        Name = filename:basename(Resource,".app"),
        {ok,[{application,App,Props}]} = file:consult(Resource),
        true = is_atom(App) andalso atom_to_list(App) =:= Name,
        false = lists:member(App,[kernel,stdlib]),
        true = is_list(Props),
        true = lists:all(fun({Key,_}) -> is_atom(Key); (_) -> false end,Props),
        Keys = [Key || {Key,_} <- Props],
        true = length(Keys) =:= length(lists:usort(Keys)),
        Version = proplists:get_value(vsn,Props),
        true = is_list(Version) andalso length(Version) > 0 andalso length(Version) =< 32,
        true = lists:all(fun(C) -> (C >= $a andalso C =< $z) orelse
             (C >= $A andalso C =< $Z) orelse (C >= $0 andalso C =< $9)
             orelse lists:member(C,"._+-") end,Version),
        Dependencies = proplists:get_value(applications,Props),
        true = is_list(Dependencies) andalso lists:all(fun is_atom/1,Dependencies),
        true = length(Dependencies) =:= length(lists:usort(Dependencies)),
        true = lists:member(kernel,Dependencies) andalso lists:member(stdlib,Dependencies),
        [] = proplists:get_value(included_applications,Props,[]),
        [] = proplists:get_value(start_phases,Props,[]),
        Env = proplists:get_value(env,Props,[]),
        true = is_list(Env),
        true = lists:all(fun({Key,_}) -> is_atom(Key); (_) -> false end,Env),
        true = length(Env) =:= length(lists:usort([K || {K,_} <- Env])),
        Registered = proplists:get_value(registered,Props,[]),
        true = is_list(Registered) andalso lists:all(fun is_atom/1,Registered),
        true = length(Registered) =:= length(lists:usort(Registered)),
        SharedNames = resource_names(Kernel,registered) ++ resource_names(Stdlib,registered),
        [] = [N || N <- Registered,lists:member(N,SharedNames)],
        Modules = proplists:get_value(modules,Props),
        true = is_list(Modules) andalso Modules =/= [],
        true = lists:all(fun is_atom/1,Modules),
        true = length(Modules) =:= length(lists:usort(Modules)),
        Reserved = [erlang,erts_internal,init,persistent_term,erl_init,zlib,erl_tracer,prim_buffer] ++
            resource_modules(Kernel) ++ resource_modules(Stdlib),
        [] = [M || M <- Modules, lists:member(M,Reserved)],
        Names = lists:sort([atom_to_list(M) || M <- Modules]),
        Names = lists:sort([filename:basename(P,".beam") ||
            P <- filelib:wildcard(filename:join(Dir,"*.beam"))]),
        Callback = case proplists:get_value(mod,Props,[]) of
            [] -> [] = Registered, library;
            {Module,Args} when is_atom(Module), is_list(Args) ->
                true = lists:member(Module,Modules), {callback,Module}
        end,
        lists:foreach(fun(M) ->
            {ok,{M,[{exports,Exports}]}} = beam_lib:chunks(
                filename:join(Dir,atom_to_list(M) ++ ".beam"),[exports]),
            case Callback of
                {callback,M} -> true = lists:member({start,2},Exports),
                                true = lists:member({stop,1},Exports);
                _ -> ok
            end
        end,Modules),
        Data = #{application => list_to_binary(Name), version => list_to_binary(Version),
                 callback => case Callback of library -> null;
                                 {callback,C} -> atom_to_binary(C) end,
                 modules => [list_to_binary(N) || N <- Names],
                 registered => [atom_to_binary(N) || N <- Registered],
                 dependencies => [atom_to_binary(N) || N <- Dependencies]},
        Data.

unique_across(Apps,Key) ->
    Values = lists:append([maps:get(Key,A) || A <- Apps]),
    true = length(Values) =:= length(lists:usort(Values)).

visit(Name,Apps,Stack,Done) ->
    case lists:member(Name,Done) of
        true -> Done;
        false ->
            false = lists:member(Name,Stack),
            [App] = [A || A <- Apps,maps:get(application,A) =:= Name],
            Dependencies = lists:sort(maps:get(dependencies,App) -- [<<"kernel">>,<<"stdlib">>]),
            Before = lists:foldl(fun(D,Acc) -> visit(D,Apps,[Name|Stack],Acc) end,Done,Dependencies),
            Before ++ [Name]
    end.

resource_modules(Path) -> resource_names(Path,modules).

resource_names(Path,Key) ->
    {ok,[{application,_,Props}]} = file:consult(Path),
    proplists:get_value(Key,Props,[]).
